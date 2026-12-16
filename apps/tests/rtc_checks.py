"""Run under the Isaac-GR00T venv with PYTHONPATH populated as in docs/rtc.md."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import numpy as np

from console_inference import Inference
from console_support import ConsoleError
from rtc_policy import CONFIG, VIEWS, RTCPolicy, mock_action, native_action, validate_obs
from rtc_sim import validate_chunk, packet, unpack
from rtc_worker import verify, playback
from rtc_observation import observation


class Checks(unittest.TestCase):
    def setUp(self):
        self.obs = observation(VIEWS,"check",np.zeros(29),0)
        self.policy = RTCPolicy()
        self.ticket = dict(seq=0,request_id="first",run="unit",config=CONFIG)
        self.out,self.reply = self.policy.get_action(self.obs,self.ticket)

    def test_unauthorized_destinations(self):
        manager = Inference("/tmp","/tmp")
        with patch.object(manager,'installed',return_value=True):
            for key in ["endpoint","root","model_path","allow_motion","record"]:
                with self.assertRaises(ConsoleError):
                    manager.command("start",dict(task="a",provider="mock",action_schema="sonic-rtc-v1",**{key:True}))

    def test_address(self):
        from rtc_target import target, resolve, listen_address
        with patch.dict(os.environ,{"RS_RTC_ALLOWED_TARGETS":"10.0.0.9:5551","RS_RTC_PORT":"5550"}):
            self.assertEqual(target({}),dict(location="local",host="127.0.0.1",port=5550))
            self.assertEqual(listen_address("localhost"),"127.0.0.1")
            self.assertEqual(listen_address("10.0.0.9"),"10.0.0.9")
            for bind in ("0.0.0.0","gpu.local","169.254.169.254","::","224.0.0.1"):
                with self.assertRaises(ValueError):
                    listen_address(bind)
            for port in [False,0,65536,"5551",5551.0,None]:
                with self.assertRaises(ValueError):
                    target(dict(port=port))
            for host in ("127.0.0.1","127.1","0x7f000001","localhost","gpu:5551","http://gpu","gpu/a","10.0.0.9 ","10.0.0.8",""):
                with self.assertRaises(ValueError):
                    target(dict(location="remote",host=host,port=5551))
            with self.assertRaisesRegex(ValueError,"未授权"):
                target(dict(location="remote",host="10.0.0.9"))
            with self.assertRaisesRegex(ValueError,"本地"):
                target(dict(host="10.0.0.9"))
            cfg=target(dict(location="remote",host="GPu.lab",port=5551))
            with patch("rtc_target.socket.getaddrinfo") as lookup:
                rec=lambda ip:(0,0,0,"",(ip,5551))
                lookup.return_value=[rec("10.0.0.9")]
                self.assertEqual(resolve(cfg),"10.0.0.9")
                for addresses in [["127.0.0.1"],["10.0.0.9","10.0.0.8"],["10.0.0.8"]]:
                    lookup.return_value=list(map(rec,addresses))
                    with self.assertRaises(ValueError):
                        resolve(cfg)

    def test_api_rejections_no_launch(self):
        manager=Inference("/tmp","/tmp")
        base=dict(action_schema="sonic-rtc-v1",provider="groot",task="pick")
        with patch.dict(os.environ,{"RS_RTC_TOKEN":"","RS_RTC_MODEL":"","RS_RTC_ALLOWED_TARGETS":""}), \
             patch.object(manager,"installed",return_value=True), patch("subprocess.Popen") as launch:
            for args in [{},{"location":"remote","host":"gpu.lab"},{"provider":"mock","port":5550},
                         {"provider":"mock","task":"  "},{"port":True},{"location":"invalid"}]:
                with self.assertRaises(ConsoleError):
                    manager.command("start",dict(base,**args))
            launch.assert_not_called()

    def test_codec_bounds(self):
        from rtc_policy import decode_rgb, RGB_SIZE, wire_observation
        import zlib
        raw=bytes(RGB_SIZE)
        for data in (zlib.compress(raw+b"x"),zlib.compress(raw)+b"x",zlib.compress(raw)[:-1],b"",None):
            with self.assertRaises(ValueError):
                decode_rgb(data)
        self.assertIs(wire_observation(self.obs,self.ticket,{})[0],self.obs)

    def test_official_client_server(self):
        # Real SDK serializers, RTCPolicy, Gr00tPolicy validation and VLA conversion.
        # Only the learned model and its processor are substituted.
        from gr00t.policy.server_client import PolicyClient
        from gr00t.policy.gr00t_policy import Gr00tPolicy, EmbodimentTag
        from rtc_policy import serve, STATE, LANG, DIMS, wire_observation, RGB_CODEC
        from rtc_worker import handshake
        import secrets, threading, torch
        from queue import Queue
        seen=[]
        class Processor:
            def __call__(self,messages):
                seen.append(messages[0]["content"])
                return {}
            def decode_action(self,x,*args):
                return dict(motion_token=x[:,:,:64],left_hand_joints=x[:,:,64:71],right_hand_joints=x[:,:,71:])
        policy=object.__new__(Gr00tPolicy)
        policy.modality_configs={k:NS(modality_keys=list(keys),delta_indices=[0]) for k,keys in
                                 dict(video=VIEWS,state=STATE,language=[LANG]).items()}
        policy.modality_configs["action"]=NS(modality_keys=list(DIMS),delta_indices=list(range(40)),
                                            action_configs=[NS(rep=NS(value="absolute"))]*3)
        policy.language_key=LANG
        policy.embodiment_tag=EmbodimentTag.resolve("unitree_g1_sonic")
        policy.processor=Processor()
        policy.collate_fn=lambda x:{"inputs":{}}
        policy.model=NS(get_action=lambda **kw:dict(action_pred=torch.zeros(1,40,78)))
        ready=Queue()
        token=secrets.token_hex(24)
        with patch.dict(os.environ,{"RS_RTC_MODEL":"sdk-test","RS_RTC_RAW":"0"}):
            t=threading.Thread(target=serve,args=(RTCPolicy(policy,"sdk-test"),0,token,ready.put),daemon=True)
            t.start()
            with PolicyClient("127.0.0.1",ready.get(timeout=5),timeout_ms=5000,api_token=token) as client:
                health=handshake(client,False)
                for raw in ("0","1"):
                    with patch.dict(os.environ,{"RS_RTC_RAW":raw}):
                        obs,options=wire_observation(self.obs,self.ticket,health)
                        self.assertEqual(options.get("video_encoding"),RGB_CODEC if raw=="0" else None)
                        action,reply=client.get_action(obs,options=options)
                        verify(action,reply,self.ticket,None)
                        self.assertEqual(seen[-1].text,"check")
                        for key,value in self.obs["video"].items():
                            np.testing.assert_array_equal(seen[-1].images[key],value[0])
                        for key,value in self.obs["state"].items():
                            np.testing.assert_array_equal(seen[-1].states[key],value[0])
                client.call_endpoint("kill",requires_input=False)
            t.join(timeout=2)
            self.assertFalse(t.is_alive())

    def test_camera_missing(self):
        self.obs["video"].pop("ego_view")
        with self.assertRaises(ValueError):
            validate_obs(self.obs,VIEWS)

    def test_bad_output(self):
        for value in [np.nan,np.inf,1.26]:
            self.out["motion_token"][0,1,5]=value
            with self.assertRaises(ValueError):
                validate_chunk(self.out)
        self.out["motion_token"]=np.zeros((1,40,29),np.float32)
        with self.assertRaises(ValueError):
            validate_chunk(self.out)

    def test_stale(self):
        with self.assertRaises(ValueError):
            verify(self.out, self.reply,dict(self.ticket,request_id="stale"),None)
        with self.assertRaises(ValueError):
            self.policy.get_action(self.obs,dict(self.ticket,seq=2))
        with self.assertRaises(ValueError):
            self.policy.get_action(self.obs,dict(self.ticket,seq=1,run="other"))

    def test_frozen(self):
        ticket = dict(self.ticket,seq=1,request_id="next")
        action,reply = self.policy.get_action(self.obs,ticket)
        verify(action,reply,ticket,self.out)
        action["motion_token"][0,0,0] += .2
        with self.assertRaises(ValueError):
            verify(action,reply,ticket,self.out)

    def test_wire(self):
        wire = packet(self.out,3,3)
        token,hands = unpack(wire,3)
        np.testing.assert_array_equal(token,self.out["motion_token"][0,3])
        self.assertEqual(hands.shape,(14,))
        for invalid, seq in [(wire,2),(wire[:-1],3),(b"X"+wire[1:],3)]:
            with self.assertRaises(ValueError):
                unpack(invalid,seq)

    def test_timeout_cancel_feedback(self):
        import time
        class Pipe:
            stage = 0
            def __init__(p):
                p.responses=[self.policy.status()]
            def poll(p,seconds=0):
                return bool(p.responses)
            def recv(p):
                return p.responses.pop(0)
            def send(p,msg):
                ticket,_ = msg
                if ticket["seq"]==0:
                    reply=dict(self.reply,run=ticket["run"],request_id=ticket["request_id"])
                    p.responses.append((self.out,reply,time.monotonic()))
        req=dict(provider="mock",chunks=2,task="check")
        folder=Path(tempfile.mkdtemp())
        sim=NS(physics=NS(positions=lambda:np.zeros(29)),step=lambda data:{})
        with self.assertRaisesRegex(ValueError,"反馈"):
            playback(folder,req,Pipe(),sim)
        folder=Path(tempfile.mkdtemp())
        (folder/"cancel").touch()
        self.assertEqual(playback(folder,req,Pipe(),sim)["state"],"stopped")
        counter=iter(range(40))
        sim.step=lambda data:dict(frame=next(counter),error_rad=0,clipped=0)
        folder=Path(tempfile.mkdtemp())
        with self.assertRaisesRegex(TimeoutError,"冻结窗口"):
            playback(folder,req,Pipe(),sim)
        self.assertEqual(len((folder/"trace.jsonl").read_text().splitlines()),28)

    def test_native_head_cpu_without_weights(self):
        import torch
        from gr00t.model.gr00t_n1d7.gr00t_n1d7 import Gr00tN1d7ActionHead
        # The installed GR00T method performs the actual denoising mask/ramp.
        # Deterministic stubs replace learned encoders and velocity predictions.
        head=NS(config=NS(action_horizon=40,add_pos_embed=False,use_alternate_vl_dit=False),
                action_dim=78,action_horizon=40,num_inference_timesteps=2,num_timestep_buckets=1000,
                action_encoder=lambda x,*args:x,model=lambda **kw:kw["hidden_states"],
                action_decoder=lambda x,*args:torch.ones_like(x)*.1)
        def predict(inputs,options):
            return Gr00tN1d7ActionHead.get_action_with_features(
                head,torch.zeros(1,1,78),torch.zeros(1,1,78),torch.zeros(1),{},inputs,options)
        class Processor:
            def __call__(self, *args):return {}
            def decode_action(self,x,*args):
                return dict(motion_token=x[:,:,:64],left_hand_joints=x[:,:,64:71],right_hand_joints=x[:,:,71:])
        policy=NS(processor=Processor(),model=NS(get_action=predict),embodiment_tag="unitree_g1_sonic",
                  _unbatch_observation=lambda x:[x],_to_vla_step_data=lambda x:NS(states={}),
                  check_observation=lambda x:None,collate_fn=lambda x:{"inputs":{}})
        previous=torch.linspace(0.,.5,40*78).reshape(1,40,78)
        action,norm=native_action(policy,self.obs,previous)
        self.assertEqual(action["motion_token"].shape,(1,40,64))
        torch.testing.assert_close(norm[:,:8],previous[:,20:28])
        diff=norm[:,8:20]-previous[:,28:40]
        self.assertTrue(torch.all(diff[:,1:]>diff[:,:-1]))
        self.assertTrue(torch.all((diff>0)&(diff<.101)))


if __name__=="__main__":
    unittest.main()
