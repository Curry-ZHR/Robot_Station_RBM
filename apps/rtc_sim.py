"""CPU-only SONIC latent-v4 receiver and fixed-base G1 MuJoCo. No robot transport."""
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DIMS = {"motion_token":64, "left_hand_joints":7, "right_hand_joints":7}
HZ, HORIZON, OVERLAP, FROZEN, RAMP = 50, 40, 20, 8, 3.0
STRIDE = HORIZON - OVERLAP


def validate_chunk(chunk):
    if not isinstance(chunk, dict) or set(chunk) != set(DIMS):
        raise ValueError("SONIC 动作字段不匹配")
    for key, dim in DIMS.items():
        value = chunk[key]
        if (not isinstance(value, np.ndarray) or value.dtype != np.float32
                or value.shape != (1, HORIZON, dim) or not np.isfinite(value).all()):
            raise ValueError(f"{key} 类型、形状或数值异常")
        if np.abs(value).max() > (1.25 if key == "motion_token" else np.pi):
            raise ValueError(f"{key} 超出仿真范围")
    return chunk


def packet(chunk, offset, frame):
    from gear_sonic.utils.teleop.zmq.zmq_planner_sender import pack_pose_message
    return pack_pose_message({
        "token_state": chunk["motion_token"][0, offset:offset+1],
        "frame_index": np.array([frame], dtype=np.int64),
        "left_hand_joints": chunk["left_hand_joints"][0, offset],
        "right_hand_joints": chunk["right_hand_joints"][0, offset],
    }, topic="pose", version=4)


def unpack(data, frame):
    from gear_sonic.utils.teleop.zmq.zmq_planner_sender import HEADER_SIZE
    start = 4 + HEADER_SIZE
    header = json.loads(data[4:start].rstrip(b"\x00"))
    fields = [(field["name"],field["dtype"],field["shape"]) for field in header["fields"]]
    if (data[:4] != b"pose" or header.get("v") != 4 or header.get("endian") != "le"
            or header.get("count") != 1 or len(data)-start != 320
            or fields != [("token_state","f32",[1,64]),("frame_index","i64",[1]),
                          ("left_hand_joints","f32",[7]),("right_hand_joints","f32",[7])]):
        raise ValueError("SONIC v4 数据包无效")
    if np.frombuffer(data, "<i8", 1, start+256)[0] != frame:
        raise ValueError("过期或乱序的动作帧")
    return np.frombuffer(data,"<f4",64,start), np.frombuffer(data,"<f4",14,start+264)


class Simulator:
    def __init__(self, root):
        import onnxruntime as ort
        from console_manual_worker import Physics
        self.names = json.loads((HERE/"static/assets/g1/profile.json").read_text())["body_joints"]
        self.physics = Physics(root/"gear_sonic_deploy/g1/g1_29dof.xml", self.names)
        params = json.loads((HERE/".runtime/rtc/parameters.json").read_text())
        self.zero, self.scale, self.forward, self.inverse = map(np.asarray, params)
        if any(x.shape != (29,) for x in (self.zero,self.scale,self.forward,self.inverse)) or not np.array_equal(
                self.forward[self.inverse], np.arange(29)):
            raise ValueError("SONIC 关节映射无效")
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 1
        self.session = ort.InferenceSession(str(root/"gear_sonic_deploy/policy/release/model_decoder.onnx"),
                                            opt, providers=["CPUExecutionProvider"])
        self.physics.data.qpos[self.physics.q] = self.zero
        self.physics.mj.mj_forward(self.physics.model, self.physics.data)
        self.last = np.zeros(29)
        self.history = [np.zeros((10,d), np.float32) for d in (3,29,29,29,3)]
        self.history[-1][:,2] = -1
        self.next = 0

    def step(self, wire):
        token, hands = unpack(wire, self.next)
        if not np.isfinite(token).all() or not np.isfinite(hands).all() or abs(token).max()>1.25 or abs(hands).max()>np.pi:
            raise ValueError("非法动作帧")
        sim = self.physics
        # Fixed base. Histories run oldest -> newest in IsaacLab order.
        for buf, value in zip(self.history[1:4], ((sim.positions()-self.zero)[self.inverse],
                              sim.data.qvel[sim.v][self.inverse], self.last)):
            buf[:-1] = buf[1:]
            buf[-1] = value
        obs = np.concatenate([token, *(h.ravel() for h in self.history)])
        raw = self.session.run(["action"], {"obs_dict":obs[None]})[0][0]
        if raw.shape != (29,) or not np.isfinite(raw).all():
            raise ValueError("SONIC 解码失败")
        self.last = raw
        proposed = self.zero + raw[self.forward] * self.scale
        target = np.clip(proposed, *sim.limits.T)
        for _ in range(10):
            sim.step(target)
        actual = sim.positions()
        if not np.isfinite(actual).all():
            raise ValueError("缺少有效的仿真反馈")
        self.next += 1
        return dict(frame=self.next-1, target=target.tolist(), actual=actual.tolist(),
                    clipped=int(np.count_nonzero(proposed != target)),
                    error_rad=float(np.max(np.abs(actual-target))))
