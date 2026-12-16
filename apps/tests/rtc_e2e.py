"""Isolated fake-driver HTTP -> real PolicyClient -> SONIC CPU -> MuJoCo regression."""
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
import uuid
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from urllib.request import Request, urlopen

from console_access import ConsoleAccess
from console_inference import Inference
from console_runtime import ConsoleRuntime
from rtc_peer import MODEL, PROMPT, peer
from server import DataPlatformHandler
from test_console_runtime import FakeDriver


class Handler(DataPlatformHandler):
    def log_message(self,*args):
        pass


def run(ip,port,token,case):
    root=Path(tempfile.mkdtemp(prefix="rtc-isolated-"))
    adapter=SimpleNamespace(runtime_dir=root,repo_root=root/"empty")
    runtime=ConsoleRuntime(adapter,SimpleNamespace(groups=lambda:[]),FakeDriver())
    runtime.inference=Inference(Path(os.environ["SONIC"]).resolve(),root)
    os.environ.update(RS_RTC_MODEL=MODEL,RS_RTC_TOKEN=token,RS_RTC_PORT=str(port))
    payload=dict(provider="groot",action_schema="sonic-rtc-v1",task=" "+PROMPT+" ")
    if case=="remote":
        os.environ["RS_RTC_ALLOWED_TARGETS"]=f"{ip}:{port}"
        os.environ["RS_RTC_PORT"]="1"  # proves UI port override
        payload.update(location="remote",host=ip,port=port)
    elif case=="builtin":
        payload["provider"]="mock"
        os.environ["RS_RTC_PORT"]="bad"
    elif case!="legacy":
        payload.update(location="local",host="127.0.0.1",port=port)
        os.environ["RS_RTC_PORT"]="1"
    if case=="auth":
        os.environ["RS_RTC_TOKEN"]=secrets.token_hex(24)
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    server.console_runtime=runtime
    # Exercise authorization and same-origin CSRF without creating an operation key on disk.
    access=ConsoleAccess.__new__(ConsoleAccess)
    access.secret=secrets.token_hex(32)
    access.hosts={"127.0.0.1"}
    server.console_access=access
    threading.Thread(target=server.serve_forever,daemon=True).start()
    origin=f"http://127.0.0.1:{server.server_port}"
    base=origin+"/api/v1/console"
    def snapshot():
        with urlopen(base+"/snapshot?mode=sim",timeout=5) as resp:
            return json.load(resp)["snapshot"]
    def post(action):
        current=snapshot()
        body=dict(mode="sim",profile_id="unitree-g1-29",expected_revision=current["revision"],
                  action=action,payload=payload if action!="stop" else {})
        headers={"Idempotency-Key":uuid.uuid4().hex,"Content-Type":"application/json",
                 "Origin":origin,"X-Console-CSRF":current["access"]["csrf_token"]}
        with urlopen(Request(base+"/inference/commands",json.dumps(body).encode(),headers),timeout=5) as response:
            assert response.status==(200 if action=="stop" else 202)
    try:
        post("connect" if case in ("probe","auth","unreachable","mock") else "start")
        deadline=time.monotonic()+65
        cancelled=False
        while time.monotonic()<deadline:
            row=snapshot()["model"]
            if not row["busy"]:
                break
            if case=="stop" and not cancelled and row["steps"]>0:
                post("stop")
                cancelled=True
            time.sleep(.1)
        else:
            raise TimeoutError("fixture did not finish")
        job=runtime.inference.job
        lines=(job/"trace.jsonl").read_text().splitlines() if (job/"trace.jsonl").exists() else []
        result={k:row.get(k) for k in ("state","message","provider","fixture","location","steps","frequency_hz","latencies_ms")}
        result["case"]=case
        result["frames"]=len(lines)
        print(json.dumps(result,ensure_ascii=False),flush=True)
        assert not row["connected"] and not row["busy"]
        assert token not in json.dumps(row) and token not in (job/"request.json").read_text()
        if case in ("nan","late","drop","auth","unreachable","mock"):
            assert row["state"]=="failed" and len(lines)==row["steps"]==(28 if case in ("late","drop") else 0)
            expected={"nan":"数值","late":"冻结","drop":"冻结","auth":"认证","unreachable":"超时","mock":"模型尚未加载"}
            assert expected[case] in row["message"]
        elif case=="probe":
            assert row["state"]=="ready" and not lines
        elif case=="stop":
            assert row["state"]=="stopped" and len(lines)<260
        else:
            assert row["state"]=="completed" and len(lines)==260 and row["steps"]==260
            if case=="builtin":
                assert row["mock"] and not row["model_loaded"]
                return
            assert row["fixture"] and not row["model_loaded"] and row["resolved_ip"]==ip and row["port"]==port
            events=[json.loads(line) for line in lines]
            for i,event in enumerate(events):
                assert event["frame"]==i and event["motion_token"][0]==(i+1)/1024
                assert len(event["actual"])==len(event["target"])==29
            ids=list(dict.fromkeys(x["request_id"] for x in events))
            assert len(ids)==12
            print(json.dumps({"ids":ids}))
    finally:
        runtime.inference.stop()
        server.shutdown()
        server.server_close()
        runtime.instance_lock.close()


if __name__=="__main__":
    case=sys.argv[1]
    if case=="remote":
        run(sys.argv[2],int(sys.argv[3]),sys.stdin.readline().strip(),case)
    elif case in ("builtin","unreachable"):
        run("127.0.0.1",1,secrets.token_hex(24),case)
    else:
        from queue import Queue
        ready=Queue()
        token=secrets.token_hex(24)
        stop=threading.Event()
        thread=threading.Thread(target=peer,args=("127.0.0.1",token,ready.put),
                    kwargs=dict(fault=case,stop=stop,views=("ego_view","left_wrist","wrist_view")),daemon=True)
        thread.start()
        try:
            run("127.0.0.1",ready.get(timeout=5),token,case)
        finally:
            stop.set()
            thread.join(timeout=2)
