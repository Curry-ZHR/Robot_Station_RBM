"""Controlled test peer for the GR00T msgpack_numpy / ZMQ wire format. No learned policy."""
import json
import zlib
import secrets
import sys
import time
import msgpack
import numpy as np
import zmq

PROMPT = "拿起蓝色积木 / pick up the blue block"
MODEL = "rtc-wire-fixture"
CONFIG = dict(action_horizon=40,rtc_overlap_steps=20,rtc_frozen_steps=8,rtc_ramp_rate=3.)
DIMS = dict(left_leg=6,right_leg=6,waist=3,left_arm=7,right_arm=7,left_hand=7,right_hand=7,projected_gravity=3)


def encode(a):
    if not isinstance(a,np.ndarray):
        raise TypeError()
    return {b"nd":True,b"type":a.dtype.str,b"kind":b"",b"shape":a.shape,b"data":a.tobytes()}


def reply(data, seqs, views, fault):
    if data["endpoint"]=="rtc_status":
        return dict(protocol="sonic-rtc-v1",model=MODEL,mock=fault=="mock",loaded=fault!="mock",
                    fixture=True,views=views,**CONFIG,**({"video_encodings":["zlib-rgb-v1"]} if fault=="remote" else {}))
    assert data["endpoint"]=="get_action"
    obs=data["data"]["observation"]
    ticket=data["data"]["options"]
    assert obs["language"]["annotation.human.task_description"]==[[PROMPT]]
    assert set(obs["video"])==set(views) and set(obs["state"])==set(DIMS)
    assert ticket["config"]==CONFIG and ticket["seq"]==len(seqs)
    assert ticket["request_id"] not in seqs
    for name,value in obs["video"].items():
        if fault=="remote":
            assert ticket["video_encoding"]=="zlib-rgb-v1"
            rgb=np.frombuffer(zlib.decompress(value),dtype=np.uint8).reshape(480,640,3)
            color=np.zeros(3,dtype=np.uint8)
            color[views.index(name)]=(ticket["seq"]*20+70)%256
            assert np.all(rgb==color)
            continue
        assert "video_encoding" not in ticket
        assert value[b"shape"]==[1,1,480,640,3] and value[b"type"]=="|u1"
        assert len(value[b"data"])==480*640*3
    for name,dim in DIMS.items():
        v=obs["state"][name]
        assert v[b"shape"]==[1,1,dim] and v[b"type"]=="<f4"
        assert np.isfinite(np.frombuffer(v[b"data"],"<f4")).all()
    seqs.append(ticket["request_id"])
    seq=ticket["seq"]
    # Absolute frame values make overlap identical. The receiver checks every token in its trace.
    action={k:np.zeros((1,40,n),np.float32) for k,n in
            (("motion_token",64),("left_hand_joints",7),("right_hand_joints",7))}
    action["motion_token"][0,:,0]=(seq*20+np.arange(40)+1)/1024
    if fault=="nan":
        action["motion_token"][0,2,0]=np.nan
    if fault=="late" and seq:
        time.sleep(.35)
    return [action,dict(run=ticket["run"],seq=seq,request_id=ticket["request_id"],rtc=bool(seq),model_ms=1.)]


def peer(ip,token,report,*,fault="",count=12,views=("ego_view",),stop=None):
    seen=[]
    with zmq.Context() as context, context.socket(zmq.REP) as sock:
        sock.linger=0
        sock.setsockopt(zmq.MAXMSGSIZE,4_000_000)
        port=sock.bind_to_random_port("tcp://"+ip)
        report(port)
        deadline=time.monotonic()+55
        while time.monotonic()<deadline and (not stop or not stop.is_set()):
            if not sock.poll(200):
                continue
            msg=msgpack.unpackb(sock.recv(),raw=False)
            if not secrets.compare_digest(msg.get("api_token",""),token):
                out={"error":"Unauthorized: Invalid API token"}
            else:
                out=reply(msg,seen,views,fault)
            if fault=="drop" and len(seen)==2:
                break
            sock.send(msgpack.packb(out,default=encode))
            if len(seen)>=count or fault=="mock":
                break
    return seen


if __name__=="__main__":
    # Token arrives through stdin, never via a file, command line or logs.
    token=sys.stdin.readline().strip()
    assert len(token)>=24
    received=peer(sys.argv[1],token,lambda port:print(port,flush=True),fault="remote",views=("ego_view","left_wrist","wrist_view"))
    print(json.dumps(dict(verified_requests=len(received),ids=received)),flush=True)
