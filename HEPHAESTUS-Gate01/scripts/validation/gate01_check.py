#!/usr/bin/env python3
"""Read-only HEPH Gate 01 preflight; Python standard library only."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]

def run(args, env=None):
    return subprocess.run(args, cwd=ROOT, env=env, capture_output=True,
                          text=True, timeout=30, check=True).stdout.strip()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--account', default=os.getenv('HEPH_EXPECTED_ACCOUNT_ID'))
    p.add_argument('--region', default=os.getenv('HEPH_REGION'))
    p.add_argument('--profile', default=os.getenv('AWS_PROFILE'))
    a = p.parse_args()
    failures = []
    def check(name, fn):
        try:
            detail = fn()
            print(f'[PASS] {name}: {detail}')
        except (ValueError, OSError, subprocess.SubprocessError, KeyError) as exc:
            failures.append(name)
            print(f'[FAIL] {name}: {exc.__class__.__name__}')
    def require(condition, detail):
        if not condition:
            raise ValueError('requirement not met')
        return detail
    def version(tool, args, pattern, minimum):
        require(shutil.which(tool), tool)
        out = run([tool, *args])
        m = re.search(pattern, out)
        require(m and tuple(map(int, m.groups())) >= minimum, tool)
        return '.'.join(m.groups())
    check('Python >= 3.11', lambda: require(sys.version_info >= (3,11), sys.version.split()[0]))
    check('Git >= 2.30', lambda: version('git',['--version'],r'git version (\d+)\.(\d+)',(2,30)))
    check('Terraform >= 1.10', lambda: version('terraform',['version','-json'],r'"terraform_version"\s*:\s*"(\d+)\.(\d+)',(1,10)))
    check('AWS CLI v2', lambda: version('aws',['--version'],r'aws-cli/(\d+)\.(\d+)',(2,0)))
    check('Repository root', lambda: require(Path(run(['git','rev-parse','--show-toplevel'])).resolve()==ROOT, 'Git root verified'))
    check('Expected account configured', lambda: require(bool(a.account and re.fullmatch(r'\d{12}',a.account) and a.account!='000000000000'), '12-digit account configured'))
    check('Region configured', lambda: require(bool(a.region and re.fullmatch(r'[a-z]{2}(?:-[a-z]+)+-\d+',a.region)), a.region))
    check('Named sandbox profile', lambda: require(bool(a.profile and a.profile!='default'), 'explicit profile selected'))
    check('No static credential environment override', lambda: require(not any(os.getenv(k) for k in ('AWS_ACCESS_KEY_ID','AWS_SECRET_ACCESS_KEY','AWS_SESSION_TOKEN','AWS_SECURITY_TOKEN')), 'clear credential variables'))
    check('No custom AWS endpoint override', lambda: require(not any(v for k,v in os.environ.items() if k.startswith('AWS_ENDPOINT_URL')), 'no endpoint override'))
    if failures:
        print('GATE 01 BLOCKED: local preflight failed; no AWS API called.')
        return 1
    env = dict(os.environ, AWS_PAGER='', AWS_IGNORE_CONFIGURED_ENDPOINT_URLS='true', AWS_MAX_ATTEMPTS='2')
    def identity():
        result = json.loads(run(['aws','--profile',a.profile,'--region',a.region,'sts','get-caller-identity','--output','json'],env))
        require(result['Account']==a.account, 'account mismatch')
        require(result['Arn'].split(':',2)[1]=='aws', 'commercial AWS partition required')
        require(not result['Arn'].endswith(':root'), 'root identity prohibited')
        return 'expected sandbox account matched; non-root identity'
    check('AWS STS identity', identity)
    print('GATE 01 LOCAL/IDENTITY PREFLIGHT ' + ('FAILED' if failures else 'PASSED; manual review still required'))
    return int(bool(failures))

if __name__ == '__main__':
    sys.exit(main())
