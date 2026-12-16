"""Finite offline run. One outstanding ZMQ request, no DDS and no action sockets."""
import argparse
import multiprocessing as mp
import json
import os
from pathlib import Path
from queue import Queue, Empty
from rtc_target import target, resolve
import secrets
import threading
import time
import uuid

import numpy as np

from console_support import atomic_json
from rtc_sim import DIMS, HZ, HORIZON, STRIDE, FROZEN, Simulator, packet, validate_chunk
from rtc_policy import CONFIG, RTCPolicy, serve, wire_observation
from rtc_observation import observation, replay


def verify(action, reply, ticket, previous):
    if not isinstance(reply,dict) or type(reply.get("seq")) is not int:
        raise ValueError("策略响应缺少有效的序列号")
    latency=reply.get("model_ms")
    if type(latency) not in (float,int) or not np.isfinite(latency) or latency<0:
        raise ValueError("策略响应的计算耗时无效")
    if any(reply.get(k)!=ticket[k] for k in ("run","seq","request_id")) or reply.get("rtc") is not bool(ticket["seq"]):
        raise ValueError("模型响应过期或乱序")
    validate_chunk(action)
    if previous is not None:
        for key in DIMS:
            if not np.allclose(action[key][:,:FROZEN], previous[key][:,STRIDE:STRIDE+FROZEN],rtol=0,atol=1e-5):
                raise ValueError(f"RTC 冻结前缀不一致: {key}")


def handshake(client, mock):
    health = client.call_endpoint("rtc_status", requires_input=False)
    if not isinstance(health,dict) or health.get("protocol")!="sonic-rtc-v1":
        raise ValueError("协议不兼容，推理机需要提供 sonic-rtc-v1 / rtc_status")
    if type(health.get("fixture",False)) is not bool:
        raise ValueError("无效的测试服务声明")
    if health.get("mock") is not mock or health.get("loaded") is not (not mock):
        raise ValueError("服务类型不符或模型尚未加载，禁止切换到模拟策略")
    if health.get("model")!=("mock" if mock else os.environ["RS_RTC_MODEL"]):
        raise ValueError("模型标识不匹配，请核对 RS_RTC_MODEL 与服务端 --model-id")
    if any(health.get(k)!=v for k,v in CONFIG.items()):
        raise ValueError("服务端 RTC 配置不兼容，请核对预测长度、重叠、冻结与渐变参数")
    views=health.get("views")
    if (not isinstance(views,list) or not views or
        any(v not in ("ego_view","left_wrist","wrist_view","right_wrist") for v in views)
        or len(set(views))!=len(views)):
        raise ValueError("模型服务返回的相机列表无效")
    return health


def policy_loop(conn, request):
    import zmq
    from gr00t.policy.server_client import PolicyClient
    mock = request["provider"]=="mock"
    if not mock and request["provider"]!="groot":
        raise ValueError("未知模型来源")
    if mock:
        token = secrets.token_hex(24)
        ready = Queue()
        server = threading.Thread(target=serve,args=(RTCPolicy(),0,token,ready.put),daemon=True)
        server.start()
        try:
            port = ready.get(timeout=6)
        except Empty:
            raise ValueError("内置模拟服务启动超时") from None
        host = "127.0.0.1"
        destination = dict(location="mock")
    else:
        token = os.getenv("RS_RTC_TOKEN","")
        if not token.strip() or not os.getenv("RS_RTC_MODEL","").strip():
            raise ValueError("未配置受信任的 RTC 服务")
        destination = target(request)
        host,port = resolve(destination),destination["port"]
        destination["resolved_ip"]=host
    phase="握手"
    try:
        # One REQ socket per finite job. Both RPCs use the same pinned peer.
        with PolicyClient(host,port,timeout_ms=2500,api_token=token) as client:
            client.socket.setsockopt(zmq.LINGER,0)
            health=handshake(client,mock)
            views=health["views"]
            chunks=request.get("chunks",12)
            if type(chunks) is not int or not 2<=chunks<=100:
                raise ValueError("动作块数量超出仿真限制")
            prompt=request["task"].strip()
            snapshots=None
            if request.get("dataset") and not request.get("probe"):
                snapshots=replay(request["dataset"],request["episode"],views,prompt,range(0,chunks*STRIDE,STRIDE))
            conn.send(dict(health,**destination))
            if request.get("probe"):
                return
            phase="推理"
            client.socket.setsockopt(zmq.RCVTIMEO,2000)
            client.socket.setsockopt(zmq.SNDTIMEO,2000)
            while True:
                msg = conn.recv()
                if msg is None:
                    return
                ticket, positions = msg
                seq = ticket["seq"]
                obs = snapshots[seq] if snapshots else observation(views,prompt,positions,seq*STRIDE)
                obs, options = wire_observation(obs,ticket,health)
                action, reply = client.get_action(obs, options=options)
                conn.send((action,reply,time.monotonic()))
    except zmq.Again:
        raise TimeoutError(f"{phase}超时，请检查服务进程、监听地址和网络") from None
    except zmq.ZMQError:
        raise ValueError(f"{phase}连接中断，未继续执行") from None
    except RuntimeError as exc:
        error=str(exc).lower()
        if "unauthorized" in error or "invalid api token" in error:
            raise ValueError("RTC 认证失败，请核对两端 RS_RTC_TOKEN") from None
        if "unknown endpoint" in error:
            raise ValueError("服务不支持 RTC 接口，请使用配套 rtc_policy.py") from None
        raise ValueError(f"策略服务拒绝{phase}，请检查推理机日志") from None


def child(conn, request):
    try:
        policy_loop(conn, request)
    except Exception as exc:
        message = str(exc) if isinstance(exc,(ValueError,TimeoutError)) else f"模型通信或观测处理失败 ({type(exc).__name__})"
        conn.send(message[:160])
    finally:
        conn.close()


def receive(conn, timeout):
    if not conn.poll(timeout):
        raise TimeoutError("等待策略进程或模型服务响应超时，已停止")
    try:
        result = conn.recv()
    except EOFError:
        raise ValueError("策略进程已断开，仿真已停止") from None
    if isinstance(result,str):
        raise ValueError(result)
    return result


def run_job(folder, request):
    context = mp.get_context("spawn")
    pipe, remote = context.Pipe()
    process = context.Process(target=child,args=(remote,request),daemon=True)
    process.start()
    remote.close()
    try:
        sim = None if request.get("probe") else Simulator(Path(request["root"]))
        return playback(folder,request,pipe,sim)
    finally:
        pipe.close()
        if process.is_alive():
            process.terminate()
        process.join(2)
        if process.is_alive():
            process.kill()
            process.join()


def playback(folder,request,pipe,sim):
    health = receive(pipe,45)
    run = uuid.uuid4().hex
    mock = health["mock"]
    chunks = request.get("chunks",12)
    views = health["views"]
    snapshots = request.get("dataset")
    progress = dict(run=run,source="replay" if snapshots else "synthetic",mock=mock,model_id=health["model"],
                    model_loaded=health["loaded"] and health.get("fixture") is not True,views=views,steps=0,chunks=0,clipped=0,state="running",
                    connected=True,isolated=True,**CONFIG)
    progress.update(provider=request["provider"],fixture=health.get("fixture") is True,
                    **{key:health[key] for key in ("location","host","port","resolved_ip") if key in health})
    if request.get("probe"):
        return dict(progress,state="ready",connected=False,message="握手通过，未发起推理。运行时重新校验目标。")
    atomic_json(folder/"status.json",progress)
    def submit(seq):
        ticket = dict(run=run,seq=seq,request_id=uuid.uuid4().hex,config=CONFIG)
        started = time.monotonic()
        pipe.send((ticket,sim.physics.positions()))
        return ticket,started

    with (folder/"trace.jsonl").open("x", buffering=1) as log:
        ticket, started = submit(0)
        active, reply, end = receive(pipe,3.)
        ms = (end-started)*1000
        verify(active,reply,ticket,None)
        progress.update(chunks=1,latency_ms=round(ms,2),request_id=ticket["request_id"])
        progress.update(max_lag_ms=0.,latencies_ms=[round(ms,2)])
        origin = time.monotonic()
        pending = None
        start = 0
        peak = 0.
        for frame in range((chunks-1)*STRIDE+HORIZON):
            due = origin+frame/HZ
            time.sleep(max(0,due-time.monotonic()))
            lag = time.monotonic()-due
            progress["max_lag_ms"] = max(progress["max_lag_ms"], round(lag*1000,2))
            if lag>=1/HZ:
                raise TimeoutError(f"帧 {frame} 错过执行周期 {lag*1000:.2f} ms，已停止")
            if (folder/"cancel").exists():
                return dict(progress,state="stopped",connected=False)
            if frame and frame%STRIDE==0 and frame//STRIDE<chunks:
                pending = submit(frame//STRIDE)
            if pending and frame%STRIDE == FROZEN:
                ticket, started = pending
                if not pipe.poll():
                    raise TimeoutError("RTC 响应超过冻结窗口 (160 ms)，可能断连，已停止")
                action, reply, end = receive(pipe,0)
                ms = (end-started)*1000
                if ms>1000*FROZEN/HZ:
                    raise TimeoutError("RTC 响应耗时超过 160 ms，已停止")
                verify(action,reply,ticket,active)
                active, start, pending = action, ticket["seq"]*STRIDE, None
                progress["latencies_ms"].append(round(ms,2))
                progress.update(chunks=ticket["seq"]+1,latency_ms=round(ms,2),request_id=ticket["request_id"])
            offset = frame-start
            feedback = sim.step(packet(active,offset,frame))
            if feedback.get("frame")!=frame:
                raise ValueError("仿真反馈缺失或序列不匹配")
            peak = max(peak,feedback["error_rad"])
            progress["clipped"] += feedback["clipped"]
            progress.update(steps=frame+1,model_ms=reply["model_ms"],offset=offset,
                            error_rad=round(feedback["error_rad"],4),peak_error_rad=round(peak,4),
                            frequency_hz=round(frame/max(.001,time.monotonic()-origin),2),
                            token_peak=round(float(abs(active["motion_token"][0,offset]).max()),4))
            log.write(json.dumps(dict(run=run,request_id=progress["request_id"],seq=start//STRIDE,
                observation_tick=start,offset=offset,wall_ms=round((time.monotonic()-origin)*1000,3),latency_ms=progress["latency_ms"],
                motion_token=active["motion_token"][0,offset].tolist(),**feedback))+"\n")
            if frame%5==0:
                atomic_json(folder/"status.json",progress)
        if progress["chunks"]!=chunks or progress["steps"]!=(chunks-1)*STRIDE+HORIZON:
            raise ValueError("反馈帧不完整")
        return dict(progress,state="completed",connected=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    folder = parser.parse_args().folder
    try:
        out = run_job(folder,json.loads((folder/"request.json").read_text()))
    except Exception as exc:
        from console_support import read_json
        msg = str(exc) if isinstance(exc,(ValueError,TimeoutError)) else type(exc).__name__
        if type(exc).__name__ in {"Again","Empty","EOFError"}:
            msg = "策略服务超时或断开"
        trace = folder/"trace.jsonl"
        steps = len(trace.read_bytes().splitlines()) if trace.exists() else 0
        atomic_json(folder/"status.json",dict(read_json(folder/"status.json"),state="failed",steps=steps,
                    connected=False,message=msg[:160]))
        raise
    atomic_json(folder/"status.json",out)
