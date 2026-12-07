# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Cache the two pinned Java HTTP projects and their build plugins before an offline run."""
import argparse
from pathlib import Path
import shutil
import subprocess
from common import BENCH, WORK, environment

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--maven',default='mvn')
    tool=shutil.which(ap.parse_args().maven)
    if not tool:ap.error('supply a Maven executable')
    tool=str(Path(tool).resolve())
    env=environment()
    env['MAVEN_OPTS']=f"-Djava.io.tmpdir={env['TMPDIR']} -Duser.home={WORK/'maven-home'}"
    for name in ('netty','spring'):
        project=WORK/'http'/('java-'+name)/'project'
        shutil.copytree(BENCH/'java'/name,project,dirs_exist_ok=True)
        with (project.parent/'prepare.log').open('w') as log:
            subprocess.run([tool,'-B','-ntp','-Dmaven.repo.local='+str(WORK/'maven'),'-f',project/'pom.xml',
                            'package','org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath',
                            '-Dmdep.outputFile='+str(project.parent/'classpath.txt')],env=env,cwd=project,stdout=log,
                           stderr=subprocess.STDOUT,check=True)
if __name__=='__main__':main()
