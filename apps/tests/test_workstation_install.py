"""Local deployment tests. No service registration, external access or devices."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "integrations/camera")]
from init_workstation import initialize
from prepare_sonic import prepare, REV, PATCHES, ADDITIONS
from prepare_xr import extract
from publish_usb import capture, endpoint, KEYS
from g1_zmq_ros2_bridge import CompletePacketGate


class Installation(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp())
        self.sonic = self.work / "SONIC source"
        self.sonic.mkdir()

    def test_xr_checksum_and_no_replacement(self):
        ext = self.sonic / "external_dependencies"
        ext.mkdir()
        pkg = self.work / "bad.deb"
        pkg.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "checksum"):
            extract(self.sonic, pkg)
        (ext / "XRoboToolkit-PC-Service-runtime").mkdir()
        with self.assertRaisesRegex(ValueError, "Refusing"):
            extract(self.sonic, pkg)

    def test_initial_config_and_no_overwrite(self):
        app = self.work / "apps"
        app.mkdir()
        (app/"console-runtime.example.json").write_bytes((ROOT/"apps/console-runtime.example.json").read_bytes())
        with self.assertRaisesRegex(ValueError, "interface"):
            initialize(app,"bad nic","10.1.2.3",15555)
        self.assertFalse((app/".runtime").exists())
        path = initialize(app,"enp5s0","10.1.2.3",15555)
        config = json.loads(path.read_text())
        self.assertEqual(config["real"]["interface"],"enp5s0")
        self.assertEqual(config["real"]["ros2_camera"]["domain_id"],99)
        self.assertEqual(config["real"]["g1_zmq_ros2"]["endpoint"],"tcp://10.1.2.3:15555")
        self.assertFalse(config["sim"]["g1_zmq_ros2"]["enabled"])
        self.assertTrue((path.parent/"readonly-paused").exists())
        with self.assertRaises(ValueError):
            initialize(app,"eno1","10.1.2.4",15555)

    def test_unit_render_never_installs(self):
        python = self.sonic / ".venv_teleop/bin/python"
        python.parent.mkdir(parents=True)
        python.symlink_to(sys.executable)
        env = dict(os.environ, HOME=str(self.work), SONIC_REPO_ROOT=str(self.sonic),
                   GROOT_ROOT=str(self.work/"other groot"), ROBOT_STATION_PUBLIC_HOST="127.0.0.1")
        def render():
            return subprocess.check_output(["bash",ROOT/"scripts/install_station_service.sh","--print"],
                                           text=True,env=env,stderr=subprocess.STDOUT)
        unit = render()
        self.assertIn('--host 127.0.0.1',unit)
        self.assertIn(str(python),unit)
        self.assertIn(env["GROOT_ROOT"],unit)
        env["ROBOT_STATION_PUBLIC_HOST"] = "10.1.2.3"
        self.assertIn('--host 0.0.0.0',render())
        env["ROBOT_STATION_PUBLIC_HOST"] = "0.0.0.0"
        with self.assertRaises(subprocess.CalledProcessError):
            render()
        self.assertFalse((self.work/".config").exists())

    def test_usb_to_ingress(self):
        self.assertEqual(endpoint("10.1.2.3",15555),"tcp://10.1.2.3:15555")
        with self.assertRaises(ValueError):
            endpoint("0.0.0.0",15555)
        cameras = {k: Mock() for k in KEYS}
        for cam in cameras.values():
            cam.retrieve.return_value = (True,Mock(ndim=3,shape=(480,640,3)))
        frame = b"\xff\xd8"+bytes(126)+b"\xff\xd9"
        packet = capture(cameras,lambda *a:(True,memoryview(frame)),lambda:100.)
        gate = CompletePacketGate(dict(zip(("head","left_wrist","right_wrist"), KEYS)))
        self.assertEqual(gate.accept(packet,100.01)["head"]["jpeg"],frame)
        cameras[KEYS[1]].grab.return_value = False
        with self.assertRaises(RuntimeError):
            capture(cameras,Mock())

    @unittest.skipUnless(os.getenv("TEST_SONIC_SOURCE"),"optional pinned SONIC git repository")
    def test_pristine_sonic_and_local_edits(self):
        src = Path(os.environ["TEST_SONIC_SOURCE"]).resolve()
        subprocess.run(["git","clone","--local","--shared","--no-checkout",src,self.sonic],check=True)
        subprocess.run(["git","-C",self.sonic,"checkout",REV,"--",*PATCHES],check=True)
        for name in ADDITIONS:
            (self.sonic/name).parent.mkdir(exist_ok=True,parents=True)
        self.assertEqual(prepare(self.sonic,True),1)
        self.assertFalse((self.sonic/".local-backups").exists())
        self.assertEqual(prepare(self.sonic),0)
        self.assertEqual(prepare(self.sonic),0)
        self.assertEqual(len(list((self.sonic/".local-backups").iterdir())),1)
        modified = self.sonic/ADDITIONS[0]
        modified.write_text("# unrelated")
        with self.assertRaises(ValueError):
            prepare(self.sonic)
        self.assertEqual(modified.read_text(),"# unrelated")
