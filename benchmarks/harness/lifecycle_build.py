# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build the allocation-lifecycle applications plus opt-in observer adapters under .build."""
import argparse,json,os,shutil,subprocess,zipfile
from pathlib import Path
from common import COMPILER, active, ROOT, BENCH, digest, environment
from http_prepare import AREA,DEPS

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--lanes',default='c,cpp,clyth,rust,go,java,javascript,csharp,csharp-aot,go-net-http,go-fiber')
    selected=set(ap.parse_args().lanes.split(','))
    out=AREA/'lifecycle';out.mkdir(parents=True,exist_ok=True)
    (AREA/'tmp').mkdir(exist_ok=True)
    env=environment()|dict(TMPDIR=str(AREA/'tmp'),GOCACHE=str(DEPS/'gocache'),GOPATH=str(DEPS/'gopath'),
                       CGO_ENABLED='0',DOTNET_PROCESSOR_COUNT='4',GOMAXPROCS='4')
    def run(cmd,cwd=out):
        subprocess.run(list(map(str,cmd)),cwd=cwd,env=env,check=True)
    cli=COMPILER;release=cli.resolve().parents[1]
    catalog=json.loads((out/'apps.json').read_text()) if (out/'apps.json').exists() else {}
    def register(lane,lang,files,cmd,entry,exe,version,extra=None,cwd=out):
        if lane not in selected:return
        active('building '+lane+' lifecycle')
        if not shutil.which(str(cmd[0])):
            catalog[lane]=dict(language=lang,status='unavailable',reason=str(cmd[0])+' missing')
            return
        try:run(cmd,cwd)
        except subprocess.CalledProcessError as error:
            catalog[lane]=dict(language=lang,status='unavailable',reason=str(error))
            return
        rec=dict(language=lang,status='built',version=version,implementation=lane+'-grow-validate-reclaim',
                 commands=[list(map(str,cmd))],run=list(map(str,entry)),executable_sha256=digest(exe),
                 source_sha256={str(f.relative_to(ROOT)):digest(f) for f in files})
        rec.update(extra or {});catalog[lane]=rec
    files={lang:BENCH/lang/'lifecycle'/name for lang,name in [('c','vector.c'),('cpp','vector.cpp'),('clyth','vector.clyth'),('rust','vector.rs'),
        ('go','main.go'),('java','Lifecycle.java'),('javascript','vector.mjs'),('csharp','Program.cs')]}
    def ver(cmd):return subprocess.check_output(cmd,text=True,stderr=subprocess.STDOUT).splitlines()[0] if shutil.which(cmd[0]) else "unavailable"
    for lang,cmd,v in [('c',[release/'libexec/zig-c.sh','-O2','-g0','-I'+str(ROOT/'third-party/cc')]+[files['c']],'Zig 0.16.0 / CC v1.4.3'),
        ('cpp',['g++','-std=c++20','-O2','-DNDEBUG',files['cpp']],ver(['g++','--version'])),('rust',['rustc','--edition=2021','-C','opt-level=2',files['rust']],ver(['rustc','--version'])),
        ('clyth',[cli,'build',files['clyth'],'--emit-llvm',out/'program.ll'],release.name)]:
        exe=out/(lang+'-app')
        register(lang,lang,[files[lang]],cmd+['-o',exe],[exe],exe,v,{'release':release.name} if lang=='clyth' else {})
    probe=BENCH/'harness/http/runtime_stats.go.in'
    for k,src in [('go',files['go']),('go-net-http',BENCH/'go/http/server.go'),('go-fiber',BENCH/'go/fiber/main.go')]:
        if k not in selected:continue
        dst=out/(k+'-source');dst.mkdir(exist_ok=True);shutil.copyfile(src,dst/'main.go');shutil.copyfile(probe,dst/'runtime_stats.go')
        if k=='go-fiber':
            for n in ('go.mod','go.sum'):shutil.copyfile(src.parent/n,dst/n)
        exe=out/(k+'-app');cmd=['go','build','-trimpath','-buildvcs=false','-o',exe,'main.go','runtime_stats.go']
        if k=='go':register(k,'go',[src,probe],cmd,[exe],exe,ver(['go','version']),cwd=dst)
        elif shutil.which('go'):run(cmd,dst)
    jprobe=BENCH/'harness/http/RuntimeStats.java';jout=out/'java';jout.mkdir(exist_ok=True)
    javac=['javac'] if shutil.which('javac') else ['java','-m','jdk.compiler/com.sun.tools.javac.Main']
    register('java','java',[files['java'],jprobe],javac+['-d',jout,files['java'],jprobe],['java','-cp',jout,'Lifecycle'],jout/'Lifecycle.class',ver(['java','--version']))
    if 'java' in selected and catalog['java']['status']=='built':
        with zipfile.ZipFile(out/'metrics.jar','w') as jar:
            jar.writestr('META-INF/MANIFEST.MF','Manifest-Version: 1.0\nPremain-Class: bench.RuntimeStats\n\n')
            jar.write(jout/'bench/RuntimeStats.class','bench/RuntimeStats.class')
    node=files['javascript'];register('javascript','javascript',[node,BENCH/'javascript/metrics.mjs'],['node','--check',node],['node',node],node,ver(['node','--version']))
    for lane in ('csharp','csharp-aot'):
        if lane not in selected:continue
        if not shutil.which('dotnet'):
            catalog[lane]=dict(language='csharp',status='unavailable',reason='dotnet missing');continue
        dst=out/lane;dst.mkdir(exist_ok=True);aot=lane.endswith('aot')
        cfg=dst/'NuGet.Config'
        cfg.write_text('<configuration><packageSources><clear/></packageSources></configuration>')
        project=files['csharp'].with_name('Lifecycle.csproj');cmd=['dotnet','publish' if aot else 'build',project,'-c','Release','-o',dst,
            '--artifacts-path',dst/'intermediate','--configfile',cfg,'--disable-build-servers','-p:UseSharedCompilation=false','-p:NuGetAudit=false']
        if aot:
            import re
            rid=re.search(r'^\s*RID:\s*(\S+)',subprocess.check_output(['dotnet','--info'],text=True),re.M)[1]
            cmd+=['-r',rid,'-p:PublishAot=true','--self-contained','true','--source',Path(shutil.which('dotnet')).resolve().parent/'library-packs']
        exe=dst/('Lifecycle' if aot else 'Lifecycle.dll')
        register(lane,'csharp',[files['csharp'],project,BENCH/'harness/http/RuntimeStats.cs'],cmd,[exe] if aot else ['dotnet',exe],exe,ver(['dotnet','--version']))
    (out/'apps.json').write_text(json.dumps(catalog,indent=2)+'\n')
if __name__=='__main__':main()
