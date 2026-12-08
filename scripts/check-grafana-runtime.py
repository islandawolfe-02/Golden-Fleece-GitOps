"""Check one native Grafana image against real Loki at the deployment limits."""
import base64
import datetime
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.parse
import yaml

LOKI="docker.io/grafana/loki"
LOKI_INDEX="sha256:4c86f2ad5003304c8da84d29da2279b04eb999d716f8089c88e4fa4a44b0781e"
CLIENT="docker.io/library/alpine"
CLIENT_INDEX="sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc"
MESSAGE='quote " and backslash \\ and snowman \u2603'
UID="academy-loki"

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def status_of(text):
    codes=re.findall(r"HTTP/\d(?:\.\d)?\s+(\d{3})",text)
    if not codes:raise OSError("No HTTP response received")
    return int(codes[-1])

def boot_user(html):
    marker=html.index("window.grafanaBootData")
    match=re.search(r"\buser:\s*",html[marker:])
    if not match:raise RuntimeError("No Grafana boot user")
    return json.JSONDecoder().raw_decode(html[marker+match.end():])[0]

def frame_lines(document):
    row=document.get("results",{}).get("A")
    if not isinstance(row,dict) or row.get("error") or row.get("status",200)!=200:
        raise RuntimeError("Grafana datasource query failed: "+repr(row))
    lines=[]
    for frame in row.get("frames") or []:
        for index,field in enumerate(frame.get("schema",{}).get("fields") or []):
            if field.get("name","").lower()=="line":
                values=frame.get("data",{}).get("values") or []
                if index>=len(values):raise RuntimeError("Missing log frame column")
                lines.extend(values[index])
    return lines

def require_record(document,expected):
    lines=frame_lines(document)
    for line in lines:
        try:record=json.loads(line)
        except json.JSONDecodeError:continue
        if record==expected:return
    raise RuntimeError("Actual Loki log record missing from Grafana frame values")

def metric_values(document):
    row=document.get("results",{}).get("A")
    if not isinstance(row,dict) or row.get("error") or row.get("status",200)!=200:
        raise RuntimeError("Grafana metric query failed: "+repr(row))
    latest=[]
    for frame in row.get("frames") or []:
        columns=frame.get("data",{}).get("values") or []
        for index,field in enumerate(frame.get("schema",{}).get("fields") or []):
            if field.get("type")!="number":continue
            if index>=len(columns):raise RuntimeError("Missing metric frame column")
            values=[v for v in columns[index] if v is not None]
            if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in values):
                raise RuntimeError("Invalid numeric metric sample")
            if values:latest.append(values[-1])
    return sorted(latest)

def require_metrics(document,expected):
    actual=metric_values(document)
    if len(actual)!=len(expected) or any(not math.isclose(a,b,rel_tol=1e-6,abs_tol=1e-9) for a,b in zip(actual,sorted(expected))):
        raise RuntimeError("Wrong metric samples: expected "+repr(expected)+", got "+repr(actual))

def native_platform(architecture, image):
    native={"aarch64":"arm64","arm64":"arm64","x86_64":"amd64","amd64":"amd64"}.get(architecture)
    if native is None or image.get("Architecture")!=native or image.get("Os")!="linux":
        raise RuntimeError("Use a native linux/amd64 or linux/arm64 image; emulation cannot verify the deployment budget")
    return native

def self_test():
    assert status_of("HTTP/1.1 200 OK")==200
    assert status_of("HTTP/1.1 302 Found\nHTTP/1.1 403 Forbidden")==403
    try:status_of("request did not connect")
    except OSError:pass
    else:raise AssertionError("Missing HTTP status accepted")
    user={"orgRole":"Viewer","isGrafanaAdmin":False}
    assert boot_user("window.grafanaBootData = { user: "+json.dumps(user)+", settings: {} };")==user
    record={"requestId":"fixture","message":MESSAGE,"kind":"actions"}
    good={"results":{"A":{"status":200,"frames":[{"schema":{"fields":[{"name":"Time"},{"name":"Line"}]},"data":{"values":[[1],[json.dumps(record)]]}}]}}}
    require_record(good,record)
    assert frame_lines({"results":{"A":{"status":200,"frames":[]}}})==[]
    echo={"results":{"A":{"status":200,"frames":[{"schema":{"meta":{"executedQueryString":"fixture"},"fields":[]},"data":{"values":[]}}]}}}
    for bad in [echo,{"results":{"A":{"status":500,"error":"failed","frames":[]}}},{}]:
        try:require_record(bad,record)
        except RuntimeError:pass
        else:raise AssertionError("Missing/error/echo-only query accepted")
    metric={"results":{"A":{"status":200,"frames":[{"schema":{"fields":[{"name":"Time","type":"time"},{"name":"Value","type":"number"}]},"data":{"values":[[1,2],[None,0.125]]}}]}}}
    require_metrics(metric,[0.125])
    assert metric_values({"results":{"A":{"status":200,"frames":[]}}})==[]
    for bad in (echo,good,{}, {"results":{"A":{"status":500,"error":"failed"}}}):
        try:require_metrics(bad,[0.125])
        except RuntimeError:pass
        else:raise AssertionError("Missing/error/echo-only metric accepted")
    for value in (True,"0.125",float("nan"),float("inf"),99):
        changed=json.loads(json.dumps(metric))
        changed["results"]["A"]["frames"][0]["data"]["values"][1]=[value]
        try:require_metrics(changed,[0.125])
        except RuntimeError:pass
        else:raise AssertionError("Invalid/wrong metric sample accepted")
    assert native_platform("aarch64", {"Os":"linux", "Architecture":"arm64"})=="arm64"
    for host,image in (("arm64",{"Os":"linux","Architecture":"amd64"}), ("unknown",{}), ("amd64",{"Os":"windows","Architecture":"amd64"})):
        try:native_platform(host,image)
        except RuntimeError:pass
        else:raise AssertionError("Emulated/unsupported platform accepted")
    print("PASS Grafana runtime self-checks (HTTP, log/metric samples, access fixtures and native platform)")

def main(image):
    repo=Path.cwd()
    inspected=json.loads(subprocess.check_output(["docker","image","inspect",image],text=True))[0]
    image_id=inspected["Id"]
    architecture=subprocess.check_output(["docker","info","--format","{{.Architecture}}"],text=True).strip()
    native=native_platform(architecture,inspected)
    pod=yaml.safe_load((repo/"base/grafana/deployment.yaml").read_text())["spec"]["template"]["spec"]
    container=pod["containers"][0]
    env={e["name"]:e.get("value") for e in container["env"]}
    if env.get("GF_AUTH_BASIC_ENABLED")!="false" or env.get("GF_SECURITY_DISABLE_INITIAL_ADMIN_CREATION")!="true":
        raise RuntimeError("Grafana login fix is missing")
    expected_pod={"runAsNonRoot":True,"runAsUser":472,"runAsGroup":472,"fsGroup":472,"seccompProfile":{"type":"RuntimeDefault"}}
    if any(pod["securityContext"].get(k)!=v for k,v in expected_pod.items()):raise RuntimeError("Review changed pod security settings")
    expected_container={"allowPrivilegeEscalation":False,"readOnlyRootFilesystem":True,"capabilities":{"drop":["ALL"]}}
    if any(container["securityContext"].get(k)!=v for k,v in expected_container.items()):raise RuntimeError("Review changed container security settings")
    if container["resources"]["limits"]!={"cpu":"500m","memory":"256Mi"} or pod["securityContext"]["runAsUser"]!=472:
        raise RuntimeError("Review changed deployment restrictions before testing")
    run_id=datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    run=repo/".git/local-docs"/("grafana-runtime-"+run_id)
    logs=run/"logs"
    logs.mkdir(parents=True)
    snapshots=run/"config"
    snapshots.mkdir()
    (snapshots/"deployment.yaml").write_bytes((repo/"base/grafana/deployment.yaml").read_bytes())
    sources={
        "datasource.yaml":repo/"base/grafana/datasource-loki.conf",
        "provider.yaml":repo/"base/grafana/dashboards-provider.conf",
        "loki.yaml":repo/"base/loki/loki-config.conf",
    }
    for name,path in sources.items():(snapshots/name).write_bytes(path.read_bytes())
    dashboards={}
    (snapshots/"dashboards").mkdir()
    for path in sorted((repo/"base/grafana/dashboards").glob("*.json")):
        body=json.loads(path.read_text())
        dashboards[body["uid"]]=body
        (snapshots/"dashboards"/path.name).write_bytes(path.read_bytes())
    if set(dashboards)!={"academy-w5-hints","p5-request-trace"}:raise RuntimeError("Unexpected provisioned dashboards")
    datasource=yaml.safe_load((snapshots/"datasource.yaml").read_text())["datasources"][0]
    if datasource["uid"]!=UID or datasource["url"]!="http://loki.gf-observability.svc.cluster.local:3100":
        raise RuntimeError("Provisioned datasource changed")
    stem="gfq-grafana-"+run_id
    network=stem+"-net"
    client=stem+"-client"
    loki=stem+"-loki"
    containers=[]
    network_created=False
    cleanup_errors=[]
    sequence=0
    requests=[]
    result={"source_commit":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),
            "image_id":image_id,"config_hashes":{str(path.relative_to(snapshots)):digest(path) for path in snapshots.rglob("*") if path.is_file()},
            "results":[],"scope":"local real Loki indexing/Grafana queries and access/restart controls; no Kubernetes/Calico or browser rendering proof"}
    print("Reports: "+str(run.relative_to(repo)),flush=True)
    def call(args,label,check=True):
        nonlocal sequence
        sequence+=1
        r=subprocess.run(args,text=True,capture_output=True,timeout=180)
        (logs/(f"{sequence:03d}-"+label+".log")).write_text(r.stdout+r.stderr)
        if check and r.returncode:raise RuntimeError(label+" exited "+str(r.returncode)+"; see "+str(logs.relative_to(repo)))
        return r
    def child(repository,index_id):
        raw=call(["docker","buildx","imagetools","inspect","--raw",repository+"@"+index_id],"index").stdout.encode()
        if "sha256:"+hashlib.sha256(raw).hexdigest()!=index_id:raise RuntimeError("Fixture index checksum mismatch")
        matches=[m for m in json.loads(raw)["manifests"] if m.get("platform",{}).get("architecture")==native and m.get("platform",{}).get("os")=="linux"]
        if len(matches)!=1:raise RuntimeError("Fixture native platform missing/ambiguous")
        return repository+"@"+matches[0]["digest"]
    def request(host,path,post=None,basic=False):
        args=["docker","exec",client,"wget","-S","-O","-","-T","20"]
        if post is not None:args+=["--header=Content-Type: application/json","--post-data="+json.dumps(post,ensure_ascii=False)]
        if basic:args+=["--header=Authorization: Basic "+base64.b64encode(b"admin:admin").decode()]
        r=call(args+["http://"+host+path],"http",False)
        status=status_of(r.stderr)
        requests.append({"host":host,"path":path,"status":status,"method":"POST" if post is not None else "GET","body":r.stdout})
        (run/"http.json").write_text(json.dumps(requests,indent=2)+"\n")
        return status,r.stdout
    def wait_ready(name,path,health):
        deadline=time.monotonic()+150
        while time.monotonic()<deadline:
            state=json.loads(call(["docker","inspect",name],"state").stdout)[0]["State"]
            if not state["Running"] or state.get("OOMKilled"):raise RuntimeError(name+" stopped or was OOM-killed")
            try:
                code,body=request(name+(":3100" if name==loki else ":3000"),path)
                if code==200 and health(body):return
            except (OSError,ValueError):pass
            time.sleep(2)
        raise RuntimeError("Readiness timed out: "+name)
    def remove(name,label):
        call(["docker","logs",name],label+"-server-log",False)
        call(["docker","rm","-f",name],label+"-remove")
        containers.remove(name)
    try:
        result["native_architecture"]=native
        alpine=child(CLIENT,CLIENT_INDEX)
        loki_image=child(LOKI,LOKI_INDEX)
        call(["docker","network","create","--internal",network],"network")
        network_created=True
        containers.append(client)
        call(["docker","run","-d","--name",client,"--network",network,"--platform","linux/"+native,"--read-only",
              "--cap-drop","ALL","--security-opt","no-new-privileges","--user","65534:65534",
              alpine,"/bin/sh","-c","exec sleep 900"],"client")
        containers.append(loki)
        loki_args=["docker","run","-d","--name",loki,"--network",network,"--network-alias","loki.gf-observability.svc.cluster.local",
                   "--platform","linux/"+native,"--read-only","--cap-drop","ALL","--security-opt","no-new-privileges",
                   "--user","10001:10001","--cpus","0.5","--memory","256m","--memory-swap","256m",
                   "--tmpfs","/tmp:uid=10001,gid=10001,mode=0700,size=16m",
                   "--tmpfs","/loki:uid=10001,gid=10001,mode=0700,size=128m",
                   "--mount",f"type=bind,src={snapshots}/loki.yaml,dst=/etc/loki/loki.yaml,readonly",
                   loki_image,"-config.file=/etc/loki/loki.yaml"]
        call(loki_args,"loki")
        wait_ready(loki,"/ready",lambda body:body.strip()=="ready")
        print("PASS real Loki readiness with repository configuration",flush=True)
        for arch in (native,):
            name=stem+"-"+arch
            inspected=json.loads(call(["docker","image","inspect",image_id],"image-"+arch).stdout)[0]
            if inspected["Architecture"]!=arch or inspected["Os"]!="linux":raise RuntimeError("Wrong runtime image platform")
            containers.append(name)
            memory=268435456
            memory_arg="256m"
            print("Checking native "+arch+" at 256Mi",flush=True)
            args=["docker","run","-d","--name",name,"--network",network,"--platform","linux/"+arch,
                  "--read-only","--cap-drop","ALL","--security-opt","no-new-privileges","--user","472:472",
                  "--cpus","0.5","--memory",memory_arg,"--memory-swap",memory_arg,
                  "--tmpfs","/tmp:uid=472,gid=472,mode=0700,size=16m",
                  "--tmpfs","/var/lib/grafana:uid=472,gid=472,mode=0700,size=64m",
                  "--mount",f"type=bind,src={snapshots}/datasource.yaml,dst=/etc/grafana/provisioning/datasources/loki.yaml,readonly",
                  "--mount",f"type=bind,src={snapshots}/provider.yaml,dst=/etc/grafana/provisioning/dashboards/provider.yaml,readonly",
                  "--mount",f"type=bind,src={snapshots}/dashboards,dst=/var/lib/grafana/dashboards,readonly"]
            for key,value in env.items():args+=["-e",key+"="+value]
            call(args+[image_id],"start-"+arch)
            host=name+":3000"
            marker="REQ-"+run_id+"-"+arch
            records={kind:{"requestId":marker,"message":MESSAGE,"kind":kind} for kind in ("nginx","egress","actions")}
            records["nginx"].update(status=200,request_time=0.125)
            records["egress"].update(status=502,request_time=0.25)
            now=time.time_ns()
            streams=[]
            for kind,record in records.items():
                labels={"session":"local-grafana"}
                labels.update({"job":"academy-w5-actions"} if kind=="actions" else {"source":kind})
                values=[[str(now),json.dumps(record,ensure_ascii=False)]]
                if kind!="actions":
                    # Noise proves JSON errors and other request IDs do not inflate the charts.
                    values.extend([[str(now+1),marker+" invalid access record"],
                                   [str(now+2),json.dumps(dict(record,requestId="unrelated-request",status=500,request_time=99))]])
                streams.append({"stream":labels,"values":values})
            code,_=request(loki+":3100","/loki/api/v1/push",post={"streams":streams})
            if code!=204:raise RuntimeError("Actual Loki rejected log records")
            start,end=str(now-60_000_000_000),str(now+180_000_000_000)
            query=urllib.parse.urlencode({"query":'{session="local-grafana"} |= "'+marker+'" | json | __error__=""',"start":start,"end":end})
            deadline=time.monotonic()+30
            while True:
                code,body=request(loki+":3100","/loki/api/v1/query_range?"+query)
                actual=[json.loads(v[1]) for stream in json.loads(body).get("data",{}).get("result",[]) for v in stream.get("values",[])]
                if code==200 and all(record in actual for record in records.values()):break
                if time.monotonic()>=deadline:raise RuntimeError("Records not actually indexed/queryable in Loki")
                time.sleep(1)
            for phase in ("startup","restart"):
                if phase=="restart":call(["docker","restart","--time","20",name],"restart-"+arch)
                wait_ready(name,"/api/health",lambda body:json.loads(body).get("database")=="ok")
                code,body=request(host,"/")
                user=boot_user(body)
                if code!=200 or user.get("orgRole")!="Viewer" or user.get("isGrafanaAdmin") is not False:raise RuntimeError("Anonymous Viewer boot context missing")
                code,body=request(host,"/api/frontend/settings")
                sources=[v for v in json.loads(body).get("datasources",{}).values() if v.get("uid")==UID]
                if code!=200 or len(sources)!=1 or sources[0]["meta"].get("signature")!="valid" or sources[0]["meta"]["info"].get("version")!="13.2.6":
                    raise RuntimeError("Installed signed Loki datasource not available")
                for uid,dashboard in dashboards.items():
                    code,body=request(host,"/api/dashboards/uid/"+uid)
                    response=json.loads(body)
                    if code!=200 or response["dashboard"]["uid"]!=uid or response["meta"].get("canEdit") is not False or response["meta"].get("canSave") is not False:
                        raise RuntimeError("Provisioned read-only dashboard unavailable")
                    for panel in dashboard["panels"]:
                        for target in panel.get("targets",[]):
                            expression=target["expr"].replace("$request_id",marker).replace("$__range","4m")
                            payload={"from":str(now//1_000_000-60000),"to":str(now//1_000_000+180000),
                                     "queries":[{"refId":"A","datasource":{"type":"loki","uid":UID},"expr":expression,
                                                 "queryType":target.get("queryType","range"),"direction":"backward","maxLines":100,"intervalMs":1000,"maxDataPoints":1000}]}
                            code,body=request(host,"/api/ds/query",post=payload)
                            if code!=200:raise RuntimeError("Anonymous Grafana datasource query rejected")
                            if panel["type"]=="logs":
                                kind="actions" if 'job="academy-w5-actions"' in expression else ("egress" if 'source="egress"' in expression else "nginx")
                                require_record(json.loads(body),records[kind])
                            else:
                                if uid!="p5-request-trace":raise RuntimeError("Review new metric dashboard fixtures")
                                expected={4:[1],5:[1],6:[0.125],7:[1,1],8:[0.125,0.25],9:[1,1]}
                                require_metrics(json.loads(body),expected[panel["id"]])
                absent={"from":str(now//1_000_000-60000),"to":str(now//1_000_000+180000),
                        "queries":[{"refId":"A","datasource":{"type":"loki","uid":UID},"expr":'{source="nginx"} |= "missing-'+marker+'"',"queryType":"range","maxLines":100}]}
                code,body=request(host,"/api/ds/query",post=absent)
                if code!=200 or frame_lines(json.loads(body)):raise RuntimeError("Absent request ID unexpectedly returned log lines")
                for basic in (False,True):
                    if request(host,"/api/admin/settings",basic=basic)[0]!=403:raise RuntimeError("Administrator settings reachable")
                if request(host,"/api/dashboards/db",post={"dashboard":{"uid":"gfq-denied-write","title":"Denied write"},"overwrite":False})[0]!=403:
                    raise RuntimeError("Anonymous dashboard write accepted")
                if request(host,"/login",post={"user":"admin","password":"admin"})[0]!=400:
                    raise RuntimeError("Unexpected enabled form authentication")
                auth_logs=call(["docker","logs",name],"auth-log-"+arch).stdout
                login_lines=[line for line in auth_logs.splitlines() if "method=POST" in line and "path=/login " in line]
                if not login_lines or "auth.client.notConfigured" not in login_lines[-1]:raise RuntimeError("Password login rejection was not the disabled form client")
                print("PASS "+arch+" "+phase+": signed plugin, SQLite/Viewer dashboards, real Loki log/metric queries, absent-ID and write/admin controls; memory="+memory_arg,flush=True)
            state=json.loads(call(["docker","inspect",name],"final-state-"+arch).stdout)[0]
            if state["State"].get("OOMKilled") or not state["State"]["Running"]:raise RuntimeError("Grafana failed under deployment limits")
            if state["HostConfig"]["Memory"]!=memory or state["HostConfig"]["NanoCpus"]!=500000000 or not state["HostConfig"]["ReadonlyRootfs"]:
                raise RuntimeError("Runtime limits differ from declaration")
            result["results"].append({"architecture":arch,"image_id":image_id,"startup":"PASS","restart_reprovisioning":"PASS",
                                      "loki_index_and_datasource_queries":"PASS","anonymous_read_only":"PASS","plugin_signature":"valid",
                                      "cpu_limit":"500m","memory_limit":memory_arg,"native":True,
                                      "deployment_memory_budget":"PASS", "request_id":marker})
            (run/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
            remove(name,"grafana-"+arch)
    finally:
        for name in reversed(containers):
            call(["docker","logs",name],"cleanup-log",False)
            removed=call(["docker","rm","-f",name],"cleanup-container",False)
            if removed.returncode and "No such container" not in removed.stderr:cleanup_errors.append(name)
        if network_created:
            removed=call(["docker","network","rm",network],"cleanup-network",False)
            if removed.returncode:cleanup_errors.append(network)
        if cleanup_errors:print("Cleanup needs attention: "+", ".join(cleanup_errors),flush=True)
    if cleanup_errors:raise RuntimeError("Test cleanup incomplete; inspect recorded resource names")
    print("PASS native "+native+" runtime at 500m CPU/256Mi before and after restart.",flush=True)
    print("PENDING browser rendering, actual Kubernetes/Calico/PVC and complete application deployment checks.",flush=True)

if __name__=="__main__":
    try:
        if sys.argv[1:]==["--self-test"]:self_test()
        elif len(sys.argv)==2:main(sys.argv[1])
        else:raise RuntimeError("Usage: check-grafana-runtime.py IMAGE|--self-test")
    except (RuntimeError,OSError,ValueError,KeyError,subprocess.SubprocessError) as error:
        raise SystemExit("STOP: "+str(error))
