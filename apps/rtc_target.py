"""Target validation shared by HTTP admission, worker and policy server (stdlib only)."""
import ipaddress
import os
import re
import socket

DEFAULT_HOST = "127.0.0.1"
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def port_number(value):
    if type(value) is not int or not 1 <= value <= 65535:
        raise ValueError("推理端口必须为 1 到 65535 的整数")
    return value


def default_port():
    raw = os.getenv("RS_RTC_PORT", "5550")
    if not re.fullmatch(r"[0-9]{1,5}", raw):
        raise ValueError("RS_RTC_PORT 必须为 1 到 65535 的整数")
    return port_number(int(raw))


def remote_ip(value):
    try:
        address = ipaddress.IPv4Address(value)
    except ValueError:
        raise ValueError("远程目标需要有效的 IPv4 地址") from None
    if (address.is_multicast or address.is_reserved or address.is_link_local or
            address.is_loopback or address in ipaddress.ip_network("0.0.0.0/8")):
        raise ValueError("远程地址不能是回环、链路本地、组播或保留地址")
    return str(address)


def listen_address(value):
    # Require an explicit IPv4 NIC, never accidentally expose all interfaces.
    if value in ("localhost", DEFAULT_HOST):
        return DEFAULT_HOST
    return remote_ip(value)


def hostname(value):
    if not isinstance(value, str) or not value or len(value) > 253 or not value.isascii():
        raise ValueError("请输入 IPv4 或 DNS 主机名")
    value = value.lower()
    if value == "localhost" or value.endswith(".localhost"):
        raise ValueError("请将本机地址用于本地模式")
    if re.fullmatch(r"[0-9.]+", value):
        return remote_ip(value)
    if not all(_LABEL.fullmatch(part) for part in value.split(".")):
        raise ValueError("只填写主机名或 IPv4，不能包含协议、端口、路径或空格")
    # Reject legacy numeric forms such as 0x7f000001 accepted by some resolvers.
    try:
        socket.inet_aton(value)
    except OSError:
        return value
    raise ValueError("请使用标准点分十进制 IPv4 地址")


def allowed_targets():
    raw = os.getenv("RS_RTC_ALLOWED_TARGETS", "").strip()
    if not raw:
        return set()
    targets = set()
    for pair in raw.split(","):
        ip, _, port = pair.strip().partition(":")
        try:
            if not re.fullmatch(r"[0-9]{1,5}",port):
                raise ValueError
            targets.add((remote_ip(ip),port_number(int(port))))
        except ValueError:
            raise ValueError("RS_RTC_ALLOWED_TARGETS 格式错误，请使用 IPv4:端口，多个目标用逗号分隔") from None
    return targets


def authorize(ip, port):
    if (ip,port) not in allowed_targets():
        raise ValueError(f"目标未授权。请在 4070 的 RS_RTC_ALLOWED_TARGETS 中加入 {ip}:{port}")


def target(payload):
    """Validate immediately without doing DNS under the console command lock."""
    mode = payload.get("location", "local")
    host = payload.get("host", DEFAULT_HOST if mode=="local" else "")
    port = port_number(payload["port"]) if "port" in payload else default_port()
    if mode == "local":
        if host not in ("localhost", DEFAULT_HOST):
            raise ValueError("本地推理仅接受 127.0.0.1 或 localhost")
        host = DEFAULT_HOST
    elif mode == "remote":
        host = hostname(host)
        if re.fullmatch(r"[0-9.]+", host):
            authorize(host,port)
        elif not allowed_targets():
            raise ValueError("未授权远程推理。请将主机对应的 IPv4:端口加入 4070 的 RS_RTC_ALLOWED_TARGETS")
    else:
        raise ValueError("推理位置必须是 local 或 remote")
    return dict(location=mode,host=host,port=port)


def resolve(config):
    """Resolve once, authorize the numeric address, then pin it for this job."""
    if config["location"]=="local":
        return DEFAULT_HOST
    host,port = config["host"],config["port"]
    if re.fullmatch(r"[0-9.]+",host):
        ip = remote_ip(host)
    else:
        try:
            addresses = socket.getaddrinfo(host,port,socket.AF_INET,socket.SOCK_STREAM)
        except socket.gaierror:
            raise ValueError("4070 无法解析推理主机名，请检查 DNS 或填写 IPv4") from None
        ips = {remote_ip(row[4][0]) for row in addresses}
        if len(ips)!=1:
            raise ValueError("主机须解析到唯一 IPv4，请直接输入已授权的 IPv4")
        ip = ips.pop()
    authorize(ip,port)
    return ip
