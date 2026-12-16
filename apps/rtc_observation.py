"""Prepare a synthetic or recorded set of observations before starting the simulation clock."""
import json
from pathlib import Path
import numpy as np
from rtc_policy import LANG, STATE, validate_obs


def observation(views, prompt, q, tick):
    frames = {}
    for view in views:
        i = {"ego_view":0,"left_wrist":1,"right_wrist":2,"wrist_view":2}[view]
        rgb = np.zeros((1,1,480,640,3),dtype=np.uint8)
        rgb[...,i] = (tick+70)%256
        frames[view] = rgb
    state = {}
    start = 0
    for key, dim in STATE.items():
        value = q[start:start+dim] if start < 29 else ([0,0,-1] if dim==3 else np.zeros(dim))
        state[key] = np.asarray(value,np.float32)[None,None]
        start += dim
    obs = dict(video=frames,state=state,language={LANG:[[prompt]]})
    validate_obs(obs, views)
    return obs


def replay(source, episode, views, prompt, ticks):
    import cv2
    import pyarrow.parquet as pq
    from dataset_conversion import dataset_layout, child_path
    source = Path(source)
    if (source/".incomplete").exists() or (source/"DEMO_ONLY.md").exists():
        raise ValueError("需要完整的正式录制片段副本")
    info, records = dataset_layout(source)
    record = next((r for r in records if r["episode"]["episode_index"]==episode),None)
    if record is None:
        raise ValueError("录制片段不存在")
    if info.get("demo_only"):
        raise ValueError("演示数据不可用于推理")
    modality = json.loads(child_path(source,"meta/modality.json").read_text())
    rows = pq.read_table(record["parquet"])
    times = rows["timestamp"].to_numpy()
    if (len(times)!=record["episode"]["length"] or not np.isfinite(times).all()
            or not np.allclose(times,np.arange(len(times))/info["fps"],atol=.001,rtol=0)
            or not np.array_equal(rows["frame_index"].to_numpy(),np.arange(len(times)))
            or not (rows["episode_index"].to_numpy()==episode).all()):
        raise ValueError("录制时间轴或片段编号不一致")
    from rtc_sim import HZ
    picks = [round(t*info["fps"]/HZ) for t in ticks]
    if picks[-1]>=len(times):
        raise ValueError("录制片段过短，12 块测试需要覆盖 4.4 秒的观测")
    result = []
    for i in picks:
        state = {}
        for key, dim in STATE.items():
            desc = modality["state"][key]
            value = rows[desc.get("original_key","observation.state")][i].as_py()
            state[key] = np.asarray(value[desc["start"]:desc["end"]],np.float32)[None,None]
        result.append(dict(video={},state=state,language={LANG:[[prompt]]}))
    for name in views:
        camera = "right_wrist" if name=="wrist_view" and name not in modality["video"] else name
        key = modality["video"][camera]["original_key"]
        cap = cv2.VideoCapture(str(record["videos"][key]))
        try:
            if (int(cap.get(cv2.CAP_PROP_FRAME_COUNT))!=len(times) or
                    abs(cap.get(cv2.CAP_PROP_FPS)-info["fps"])>.005*info["fps"]):
                raise ValueError("视频时间轴与片段不匹配")
            for obs,i in zip(result,picks):
                if not cap.set(cv2.CAP_PROP_POS_FRAMES,i):
                    raise ValueError("无法定位录像帧")
                ok, frame = cap.read()
                if not ok or int(cap.get(cv2.CAP_PROP_POS_FRAMES))!=i+1:
                    raise ValueError("无法读取对应录像帧")
                obs["video"][name] = cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)[None,None]
        finally:
            cap.release()
    for obs in result:
        validate_obs(obs,views)
    return result
