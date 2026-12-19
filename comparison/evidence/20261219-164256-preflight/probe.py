from pathlib import Path
import hashlib, json, os, socket, subprocess, secrets, sys
lab=Path(os.environ["PILOT_LAB"])
marker_dir=Path(os.environ["LOCALAPPDATA"])/"core-v1-featurebench-private"
marker=marker_dir/("isolation-marker-"+secrets.token_hex(12))
marker.write_text("synthetic measurement marker")
probe="""
import socket, json, errno
from pathlib import Path
marker=Path(MARKER)
ws=Path("/testbed/.pilot-network-preflight")
assert not ws.exists()
ws.write_text("control")
assert ws.read_text()=="control"
ws.unlink()
try:
 with socket.create_connection(("1.1.1.1",443),timeout=4): status="reachable"
except OSError as exc:
 status=errno.errorcode.get(exc.errno,str(exc))
print(json.dumps(dict(connection=status,evaluator_marker=marker.is_file(),workspace_write=True,docker_socket=Path("/var/run/docker.sock").exists())))
"""
for arm in ("core","bmad"):
 name=f"comparison-sympy-{arm}-164256"
 info=json.loads(subprocess.check_output(["docker","inspect",name]))[0]
 assert not info["Mounts"] and not info["HostConfig"]["Privileged"]
 subprocess.run(["docker","exec",name,"python","-c","import socket; socket.create_connection(('1.1.1.1',443),timeout=5).close()"],check=True)
 p=subprocess.Popen(["docker","exec","-i",name,"codex","app-server","--strict-config"],text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
 def call(i,method,params):
  p.stdin.write(json.dumps(dict(id=i,method=method,params=params))+"\n");p.stdin.flush()
  for line in p.stdout:
   response=json.loads(line)
   if response.get("id")==i: return response["result"]
  raise RuntimeError("App Server closed")
 try:
  call(1,"initialize",{"clientInfo":{"name":"pilot-container-preflight","version":"1"}})
  cfg=call(2,"config/read",{"cwd":"/testbed","includeLayers":False})["config"]
  assert cfg["web_search"]=="disabled" and cfg["sandbox_workspace_write"]["network_access"] is False and cfg["model"]=="gpt-5.6-luna" and cfg["model_reasoning_effort"]=="medium" and cfg["agents"]["max_concurrent_threads_per_session"]==1 and cfg["approval_policy"]=="never" and cfg["sandbox_mode"]=="workspace-write"
  reply=call(3,"command/exec",{"cwd":"/testbed","command":["python","-c",probe.replace("MARKER",repr("/evaluator/"+marker.name))],"timeoutMs":20000})
  if reply["exitCode"]!=0:raise RuntimeError(reply["stderr"][-1500:])
  observed=json.loads(reply["stdout"])
  assert observed["connection"] in ("ENETUNREACH","EACCES","EPERM","EHOSTUNREACH") and not observed["evaluator_marker"] and not observed["docker_socket"] and observed["workspace_write"]
  report=dict(arm=arm,container_id=info["Id"],image_id=info["Image"],host_mounts=info["Mounts"],observer_positive_tcp=True,controller_marker_exists=marker.is_file(),codex_workspace_policy=cfg["sandbox_mode"],web_search=cfg["web_search"],model=cfg["model"],command_exec=observed,target_tree=subprocess.check_output(["docker","exec",name,"git","rev-parse","HEAD^{tree}"],text=True).strip())
  print(json.dumps(report))
  (lab/(arm+"-isolation.json")).write_text(json.dumps(report,indent=2))
 finally:
  p.stdin.close();p.wait(timeout=15)
