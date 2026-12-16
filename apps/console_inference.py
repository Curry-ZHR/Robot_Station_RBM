"""Launch one finite isolated RTC simulation. Only authorized network destinations."""
import os
from pathlib import Path
import signal
import subprocess
import threading
import uuid

from console_support import ConsoleError, atomic_json, read_json
from dataset_conversion import SOURCE_NAME, child_path
from rtc_target import target,default_port,allowed_targets

HERE = Path(__file__).resolve().parent


class Inference:
    def __init__(self, root, directory):
        self.root = Path(root)
        self.path = Path(directory)/"rtc"
        self.groot = Path(os.getenv("GROOT_ROOT",self.root.parent/"Isaac-GR00T"))
        self.python = self.groot/".venv/bin/python"
        self.job = self.process = None
        self.lock = threading.RLock()

    def installed(self):
        return all(p.exists() for p in (self.python, HERE/".runtime/rtc/parameters.json",
            HERE/".runtime/rtc/deps",self.root/"gear_sonic_deploy/policy/release/model_decoder.onnx"))

    def active(self):
        return self.process is not None and self.process.poll() is None

    def status(self):
        with self.lock:
            row = read_json(self.job/"status.json") if self.job else {}
            if row.get("state") in {"running","connecting"} and not self.active():
                row.update(state="failed",connected=False,message="仿真进程意外退出")
            try:
                port = default_port()
            except ValueError:
                port = None
            try:
                authorized = bool(allowed_targets())
            except ValueError:
                authorized = False
            return {"default_port":port,"supports_targets":True,"remote_allowed":authorized,"state":"disconnected","connected":False,"steps":0,**row,
                    "isolated":True,"installed":self.installed(),"busy":self.active(),
                    "remote_configured":bool(os.getenv("RS_RTC_TOKEN","").strip() and os.getenv("RS_RTC_MODEL","").strip()),
                    "adapter":{"validated":bool(row.get("steps")),"dimension":78,"unit":"64 token + 7 + 7 rad",
                               "frequency_hz":50,"semantic":"SONIC v4 / MuJoCo"}}

    def stop(self):
        with self.lock:
            if self.active():
                (self.job/"cancel").touch()
                self._terminate(self.process)
                atomic_json(self.job/"status.json",dict(read_json(self.job/"status.json"),
                            state="stopped",connected=False,message="已停止隔离仿真"))
        return {"message":"RTC 仿真已停止"}

    @staticmethod
    def _terminate(proc):
        if proc.poll() is None:
            try:
                os.killpg(proc.pid,signal.SIGTERM)
                proc.wait(timeout=2)
            except ProcessLookupError:
                pass
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait(timeout=2)

    def _watch(self, proc, folder):
        try:
            proc.wait(timeout=90)
        except subprocess.TimeoutExpired:
            with self.lock:
                if proc.poll() is None:
                    self._terminate(proc)
                    atomic_json(folder/"status.json",dict(read_json(folder/"status.json"),state="failed",connected=False,message="RTC 仿真超时，已停止"))

    def command(self, action, payload):
        with self.lock:
            if action in ("disconnect","stop"):
                result = self.stop()
                if action=="disconnect":
                    self.job = None
                return result
            if action not in ("connect","start") or payload.get("action_schema")!="sonic-rtc-v1":
                raise ConsoleError("仅开放 SONIC RTC 隔离仿真",501,"not_implemented")
            if self.active():
                raise ConsoleError("已有 RTC 任务运行",409,"task_conflict")
            if not self.installed():
                raise ConsoleError("请先部署 RTC 仿真依赖",412,"rtc_missing")
            if set(payload)-{"action_schema","provider","task","dataset","episode","location","host","port"}:
                raise ConsoleError("不支持该参数，请使用 location、host、port 指定推理目标")
            provider = payload.get("provider")
            task = payload.get("task","")
            if provider not in ("mock","groot") or not isinstance(task,str) or len(task)>512 or (action=="start" and not task.strip()):
                raise ConsoleError("请指定模型来源及任务指令")
            address = {}
            if provider=="mock":
                if {"location","host","port"}.intersection(payload):
                    raise ConsoleError("模拟策略不能指定推理服务地址")
            else:
                try:
                    address=target(payload)
                except ValueError as exc:
                    raise ConsoleError(str(exc),400,"rtc_invalid_target") from None
            if provider=="groot" and not self.status()["remote_configured"]:
                raise ConsoleError("4070 未设置 RS_RTC_MODEL 和 RS_RTC_TOKEN，请先配置模型标识和令牌",412,"rtc_unconfigured")
            req = dict(root=str(self.root),provider=provider,task=task.strip() if action=="start" else "",probe=action=="connect",**address)
            name = payload.get("dataset","")
            if action=="start" and (not isinstance(name,str) or type(payload.get("episode",0)) is not int or payload.get("episode",0)<0):
                raise ConsoleError("数据集名或片段编号无效")
            if name and action=="start":
                index = payload.get("episode",0)
                if not SOURCE_NAME.fullmatch(name) or name=="conversions":
                    raise ConsoleError("数据集名或片段编号无效")
                base = self.root/"outputs"
                if not (base/name).is_dir() or (base/name).is_symlink():
                    raise ConsoleError("找不到本地录制片段")
                req.update(dataset=str(child_path(base,name)),episode=index)
            job = self.path/uuid.uuid4().hex
            job.mkdir(parents=True,mode=0o700)
            atomic_json(job/"request.json",req)
            atomic_json(job/"status.json",dict(state="connecting",mock=provider=="mock",provider=provider,connected=False,**address))
            env = dict(os.environ,NO_ALBUMENTATIONS_UPDATE="1",HF_HUB_OFFLINE="1",CUDA_VISIBLE_DEVICES="",OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",
                       PYTHONPATH=os.pathsep.join(map(str,[HERE/".runtime/rtc/deps",self.root,self.groot])))
            with (job/"worker.log").open("xb") as log:
                proc = subprocess.Popen([str(self.python),str(HERE/"rtc_worker.py"),str(job)],
                    cwd=HERE,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                    start_new_session=True)
            self.job,self.process = job,proc
            threading.Thread(target=self._watch,args=(proc,job),daemon=True).start()
            return dict(state="running",message="正在检查推理服务，等待握手" if action=="connect" else "已提交隔离仿真任务，等待工作进程反馈")
