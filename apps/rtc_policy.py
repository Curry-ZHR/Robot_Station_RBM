"""RTC extension to Isaac-GR00T PolicyServer. One session per client run."""
import argparse
import os
import time
import zlib

import numpy as np

from rtc_target import listen_address, port_number
from rtc_sim import DIMS, HORIZON, OVERLAP, FROZEN, RAMP, STRIDE, validate_chunk

CONFIG = dict(action_horizon=HORIZON, rtc_overlap_steps=OVERLAP,
              rtc_frozen_steps=FROZEN, rtc_ramp_rate=RAMP)
LANG = "annotation.human.task_description"
STATE = dict(left_leg=6, right_leg=6, waist=3, left_arm=7, right_arm=7,
             left_hand=7, right_hand=7, projected_gravity=3)
VIEWS = ("ego_view","left_wrist","wrist_view")


RGB_CODEC = "zlib-rgb-v1"
RGB_SHAPE = (1,1,480,640,3)
RGB_SIZE = 480*640*3


def wire_observation(obs, ticket, health):
    # No change to legacy packets unless both sides opt into this extension.
    if (health.get("video_encodings") != [RGB_CODEC] or os.getenv("RS_RTC_RAW") == "1"):
        return obs,ticket
    frames = {k:zlib.compress(v.tobytes(),3) for k,v in obs["video"].items()}
    if sum(map(len,frames.values())) >= RGB_SIZE*len(frames):
        return obs,ticket
    return dict(obs,video=frames),dict(ticket,video_encoding=RGB_CODEC)


def decode_rgb(data):
    if not isinstance(data,bytes) or len(data)>RGB_SIZE+4096:
        raise ValueError("无效的 RGB 压缩帧")
    decoder=zlib.decompressobj()
    try:
        raw=decoder.decompress(data,RGB_SIZE+1)
    except zlib.error:
        raise ValueError("RGB 解压失败") from None
    if len(raw)!=RGB_SIZE or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError("RGB 压缩帧长度错误")
    return np.frombuffer(raw,np.uint8).reshape(RGB_SHAPE).copy()


def validate_obs(obs, views):
    if set(obs["video"]) != set(views) or set(obs["state"]) != set(STATE):
        raise ValueError("观测通道不匹配")
    for image in obs["video"].values():
        if image.dtype != np.uint8 or image.shape != (1,1,480,640,3):
            raise ValueError("需要 640×480 RGB 图像")
    for key, dim in STATE.items():
        value = obs["state"][key]
        if value.dtype != np.float32 or value.shape != (1,1,dim) or not np.isfinite(value).all():
            raise ValueError(f"观测无效: {key}")
    if not obs["language"][LANG][0][0].strip():
        raise ValueError("缺少任务指令")


def native_action(policy, observation, previous):
    """Keep the previous normalized trajectory on the model server (absolute SONIC actions)."""
    import torch
    from gr00t.policy.gr00t_policy import MessageType, _rec_to_dtype
    policy.check_observation(observation)
    step = policy._to_vla_step_data(policy._unbatch_observation(observation)[0])
    processed = policy.processor([dict(type=MessageType.EPISODE_STEP.value, content=step)])
    inputs = _rec_to_dtype(policy.collate_fn([processed]), dtype=torch.bfloat16)
    if previous is not None:
        inputs["inputs"]["action"] = previous
    with torch.inference_mode():
        prediction = policy.model.get_action(**inputs, options=CONFIG if previous is not None else None)
        norm = prediction["action_pred"].detach()
    states = {k:v[None] for k,v in step.states.items()}
    decoded = policy.processor.decode_action(norm.float().cpu().numpy(), policy.embodiment_tag, states)
    return {k:v.astype(np.float32) for k,v in decoded.items()}, norm


def mock_action(seq, previous):
    from gear_sonic.utils.inference.initial_poses import LATENT_INITIAL_MOTION_TOKEN
    time.sleep(.035)  # Deterministic delay exercises overlap while playback continues.
    out = {k: np.zeros((1,HORIZON,d),np.float32) for k,d in DIMS.items()}
    out["motion_token"][:] = LATENT_INITIAL_MOTION_TOKEN.reshape(-1)
    out["motion_token"][0,:,0] += .02*np.sin((np.arange(HORIZON)+seq*STRIDE)*.15+seq*.1)
    if previous is not None:
        t = np.linspace(0.,1.,OVERLAP-FROZEN+2)[1:-1]
        ramp = (1-np.exp(-RAMP*t))/(1-np.exp(-RAMP))
        weight = np.r_[np.zeros(FROZEN),ramp].astype(np.float32)[None,:,None]
        for k in DIMS:
            old = previous[k][:,-OVERLAP:]
            out[k][:,:OVERLAP] = old + weight*(out[k][:,:OVERLAP]-old)
    return out, out


class RTCPolicy:
    def __init__(self, model=None, name="mock"):
        self.model, self.name = model, name
        self.views = list(VIEWS)
        if model is not None:
            conf = model.modality_configs
            self.views = list(conf["video"].modality_keys)
            if (not self.views or not set(self.views).issubset((*VIEWS,"right_wrist"))
                    or list(conf["action"].modality_keys)!=list(DIMS)
                    or list(conf["action"].delta_indices)!=list(range(HORIZON))
                    or set(conf["state"].modality_keys)!=set(STATE)
                    or model.language_key!=LANG
                    or any(list(conf[k].delta_indices)!=[0] for k in ("video","state","language"))
                    or not conf["action"].action_configs
                    or any(str(a.rep.value).lower()!="absolute" for a in conf["action"].action_configs)):
                raise ValueError("需要 G1 SONIC 绝对动作配置")
        self.reset()

    def reset(self, options=None):
        self.previous, self.run, self.seq = None, None, -1
        return {}

    def status(self):
        return dict(protocol="sonic-rtc-v1", model=self.name, mock=self.model is None,
                    video_encodings=[] if os.getenv("RS_RTC_RAW")=="1" else [RGB_CODEC],
                    loaded=self.model is not None, views=self.views, **CONFIG)

    def get_action(self, observation, options):
        run, seq, rid = options["run"], options["seq"], options["request_id"]
        if not run or type(seq) is not int or seq<0 or options.get("config") != CONFIG:
            raise ValueError("RTC 参数错误")
        if seq and (self.run!=run or seq!=self.seq+1 or self.previous is None):
            raise ValueError("RTC 序列不匹配")
        if "video_encoding" in options:
            if (options["video_encoding"]!=RGB_CODEC or os.getenv("RS_RTC_RAW")=="1"
                    or set(observation["video"])!=set(self.views)):
                raise ValueError("视频编码或视角不兼容")
            observation=dict(observation,video={k:decode_rgb(v) for k,v in observation["video"].items()})
        validate_obs(observation, self.views)
        previous = self.previous if seq else None
        started = time.monotonic()
        action, cache = (native_action(self.model, observation, previous) if self.model is not None
                         else mock_action(seq, previous))
        validate_chunk(action)
        self.previous, self.run, self.seq = cache, run, seq
        return action, dict(run=run,seq=seq,request_id=rid,rtc=bool(seq),
                            model_ms=round((time.monotonic()-started)*1000,2))


def serve(policy, port, token, notify=None, *, bind="127.0.0.1"):
    bind = listen_address(bind)
    if port != 0 or notify is None:
        port_number(port)
    if not token or not token.strip():
        raise ValueError("RS_RTC_TOKEN required")
    from gr00t.policy.server_client import PolicyServer
    with PolicyServer(policy, host=bind, port=port, api_token=token) as server:
        server.register_endpoint("rtc_status", policy.status, requires_input=False)
        if notify:
            import zmq
            notify(int(server.socket.getsockopt_string(zmq.LAST_ENDPOINT).split(":")[-1]))
        server.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--port", type=int, default=5550)
    parser.add_argument("--bind", default="127.0.0.1", help="Local IPv4 on a trusted network, default loopback")
    args = parser.parse_args()
    try:
        args.bind = listen_address(args.bind)
        port_number(args.port)
    except ValueError as exc:
        parser.error(str(exc))
    if not os.getenv("RS_RTC_TOKEN","").strip() or not args.model_id.strip():
        parser.error("RS_RTC_TOKEN and model ID required")
    from gr00t.policy.gr00t_policy import Gr00tPolicy
    policy = Gr00tPolicy("unitree_g1_sonic", args.checkpoint, device="cuda")
    serve(RTCPolicy(policy,args.model_id), args.port, os.environ["RS_RTC_TOKEN"],bind=args.bind)
