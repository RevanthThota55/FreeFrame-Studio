"""Install the optional beat tracker in this project only, or verify an existing installation."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'pipeline'))
os.environ.update(UV_CACHE_DIR=str(ROOT/'models'/'uv-cache'), OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
MODEL_URL = 'https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt'
PACKAGES = ('beat-this==1.1.0', 'rotary-embedding-torch==0.9.2', 'soxr==1.2.0')


def verify_checkpoint(path, expected):
    with path.open('rb') as src:
        if hashlib.file_digest(src,'sha256').hexdigest()!=expected:
            raise ValueError('Unexpected checkpoint. Check the upstream release.')


def main():
    if Path(sys.prefix).resolve()!=(ROOT/'envs'/'main').resolve():
        raise SystemExit('Use the project interpreter in '+str(ROOT/'envs'/'main'))
    import director_beats as beats
    from importlib.metadata import distributions
    packages={d.metadata['Name'].lower().replace('_','-'):d.version
              for d in distributions(path=[str(beats.TOOLS)])}
    if any(packages.get(name)!=v for name,v in (p.split('==') for p in PACKAGES)):
        subprocess.run(['uv','pip','install','--python',sys.executable,'--target',str(beats.TOOLS),
                        '--only-binary',':all:','--no-deps',*PACKAGES],check=True)
    if not beats.WEIGHTS.exists():
        part=beats.WEIGHTS.with_suffix('.ckpt.part')
        subprocess.run(['curl.exe','--silent','--show-error','--fail','--location','--proto','=https',
                        '--max-time','180','--retry','1','--output',str(part),MODEL_URL],check=True)
        verify_checkpoint(part,beats.DIGEST)
        part.rename(beats.WEIGHTS)
    verify_checkpoint(beats.WEIGHTS,beats.DIGEST)
    sys.path.insert(0,str(beats.TOOLS))
    from beat_this.inference import Audio2Beats
    Audio2Beats(checkpoint_path=str(beats.WEIGHTS),device='cpu',dbn=False)
    print('Verified offline beat tracker in',beats.TOOLS)


if __name__=='__main__':
    main()
