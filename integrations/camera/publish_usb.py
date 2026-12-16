"""Optional three-view V4L2 camera source. No DDS, motion SDK or robot commands."""
import argparse
from contextlib import ExitStack
import ipaddress
from pathlib import Path
import time

KEYS = ("ego_view", "left_wrist", "right_wrist")


def endpoint(host, port):
    address = ipaddress.IPv4Address(host)
    if not any(address in ipaddress.ip_network(network) for network in
               ("127.0.0.0/8", "192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")) or not 1 <= port <= 65535:
        raise ValueError("Use a specific loopback or private IPv4 address and valid port")
    return f"tcp://{address}:{port}"


def capture(cameras, encode, clock=time.time):
    stamps, images = {}, {}
    for key in KEYS:
        if not cameras[key].grab():
            raise RuntimeError(f"Failed to grab {key}")
        stamps[key] = clock()
    if max(stamps.values()) - min(stamps.values()) > .1:
        return None
    for key in KEYS:
        ok, frame = cameras[key].retrieve()
        if not ok or frame is None or frame.ndim != 3 or frame.shape[2] != 3:
            raise RuntimeError(f"Missing color image: {key}")
        ok, buffer = encode(".jpg", frame)
        if not ok:
            raise RuntimeError(f"Failed to encode {key}")
        images[key] = buffer.tobytes()
    return {"images": images, "timestamps": stamps}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in KEYS:
        parser.add_argument("--" + key.replace("_", "-"), type=Path, required=True)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=15555)
    args = parser.parse_args()
    target = endpoint(args.bind, args.port)
    paths = {key: getattr(args, key).resolve(strict=True) for key in KEYS}
    if len(set(paths.values())) != 3 or not all(p.parent == Path("/dev") and p.name.startswith("video")
                                              and p.is_char_device() for p in paths.values()):
        parser.error("Choose three different V4L2 color devices")
    import cv2
    import msgpack
    import zmq
    with ExitStack() as stack:
        context = zmq.Context()
        stack.callback(context.term)
        publisher = context.socket(zmq.PUB)
        stack.callback(publisher.close, linger=0)
        publisher.setsockopt(zmq.SNDHWM, 2)
        publisher.bind(target)
        cameras = {}
        for key, path in paths.items():
            camera = cv2.VideoCapture(str(path), cv2.CAP_V4L2)
            stack.callback(camera.release)
            if not camera.isOpened():
                raise RuntimeError(f"Cannot open {key} at {path}")
            for option, value in ((cv2.CAP_PROP_FRAME_WIDTH, 640), (cv2.CAP_PROP_FRAME_HEIGHT, 480),
                                  (cv2.CAP_PROP_FPS, 30), (cv2.CAP_PROP_BUFFERSIZE, 1)):
                camera.set(option, value)
            cameras[key] = camera
        count = 0
        last = time.monotonic()
        while True:
            message = capture(cameras, cv2.imencode)
            if message:
                publisher.send(msgpack.packb(message, use_bin_type=True))
                count += 1
            if time.monotonic() - last >= 5:
                print(f"{target}: {count} complete sets sent in {time.monotonic()-last:.1f}s", flush=True)
                last, count = time.monotonic(), 0


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
