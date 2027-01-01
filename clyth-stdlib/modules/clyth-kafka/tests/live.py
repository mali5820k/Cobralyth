# SPDX-License-Identifier: MIT
"""Start an isolated KRaft quorum and run one client per fresh cluster."""
import os,sys,time,secrets,subprocess as sp,tempfile,socket,base64
from pathlib import Path
k=Path(sys.argv[1]).resolve()
def run(exe,d):
    env=dict(os.environ,KAFKA_HEAP_OPTS="-Xms96m -Xmx320m -XX:ActiveProcessorCount=2",LOG_DIR=str(d/'logs'))
    def cli(name,*args):
        return sp.check_output([k/'bin'/('kafka-'+name+'.sh'),*args],env=env,cwd=d,text=True,timeout=55)
    sockets=[socket.socket() for i in range(9)]
    for s in sockets:s.bind(('127.0.0.1',0))
    ports=[s.getsockname()[1] for s in sockets]
    for s in sockets:s.close()
    password=secrets.token_hex(16)
    (d/'password').write_text(password)
    (d/'wrong').write_text(secrets.token_hex(16))
    voters=','.join(f'{i+1}@127.0.0.1:{ports[i+6]}' for i in range(3))
    cluster=base64.urlsafe_b64encode(os.urandom(16)).decode().rstrip('=')
    processes=[]
    client=None
    try:
        for i in range(3):
            config=d/f'{i}.properties'
            config.write_text(f'''process.roles=broker,controller
node.id={i+1}
controller.quorum.voters={voters}
listeners=ADMIN://127.0.0.1:{ports[i]},CLIENT://127.0.0.1:{ports[i+3]},CONTROLLER://127.0.0.1:{ports[i+6]}
advertised.listeners=ADMIN://127.0.0.1:{ports[i]},CLIENT://127.0.0.1:{ports[i+3]}
listener.security.protocol.map=ADMIN:PLAINTEXT,CLIENT:SASL_PLAINTEXT,CONTROLLER:PLAINTEXT
listener.name.client.scram-sha-256.sasl.jaas.config=org.apache.kafka.common.security.scram.ScramLoginModule required;
sasl.enabled.mechanisms=SCRAM-SHA-256
inter.broker.listener.name=ADMIN
controller.listener.names=CONTROLLER
log.dirs={d}/db{i}
offsets.topic.replication.factor=3
min.insync.replicas=2
auto.create.topics.enable=false
''')
            cli('storage','format','-t',cluster,'-c',config,'--add-scram','SCRAM-SHA-256=[name=client,password='+password+']')
        for i in range(3):
            with (d/f'{i}.log').open('w') as f:
                processes.append(sp.Popen([k/'bin/kafka-server-start.sh',d/f'{i}.properties'],cwd=d,env=env,stdout=f,stderr=sp.STDOUT))
        def wait(test):
            for _ in range(600):
                if test():return
                time.sleep(.1)
            raise TimeoutError()
        wait(lambda:all('Kafka Server started' in (d/f'{i}.log').read_text() for i in range(3)) or any(p.poll()!=None for p in processes))
        if any(p.poll()!=None for p in processes):raise RuntimeError('startup failed')
        server=f'127.0.0.1:{ports[1]}'
        print(cli('topics','--bootstrap-server',server,'--create','--topic','events','--replica-assignment','1:2:3'),flush=True)
        client=sp.Popen([exe,*map(str,ports[3:6])],cwd=d)
        wait(lambda:(d/'committed').exists() or client.poll()!=None)
        if not (d/'committed').exists():raise RuntimeError(('client',client.poll()))
        processes[0].kill()
        processes[0].wait(timeout=10)
        for _ in range(15):
            desc=cli('topics','--bootstrap-server',server,'--describe','--topic','events')
            if 'Leader: 2' in desc or 'Leader: 3' in desc:break
        else: raise TimeoutError("No replacement leader")
        print(desc,flush=True)
        (d/'stopped').write_text('1')
        if client.wait(timeout=40): raise RuntimeError(('client',client.returncode))
    except Exception:
        for i in range(3):
            f=d/f'{i}.log'
            if f.exists(): print('\n'.join(line for line in f.read_text().splitlines() if 'ERROR' in line or 'Exception' in line)[-700:])
        raise
    finally:
        for p in processes+([client] if client else []):
            if p.poll() is None:p.terminate()
        for p in processes+([client] if client else []):
            try:p.wait(timeout=8)
            except sp.TimeoutExpired:p.kill();p.wait()
for arg in sys.argv[2:]:
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:run(Path(arg).resolve(),Path(folder))
