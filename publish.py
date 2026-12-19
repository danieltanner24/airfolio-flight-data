"""Publish public observations in dated release assets, keeping large files out of git."""
import hashlib,json,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def publish(folder):
    manifest=ROOT/'paths.json'
    index=json.loads(manifest.read_text()) if manifest.exists() else {}
    next_upload=0
    for day in sorted({p.name[:10] for p in folder.glob('*.zip')}):
        parts=[folder/f'{day}-{i}.zip' for i in range(16)]
        hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in parts]
        if index.get(day)==hashes:continue
        time.sleep(max(0,next_upload-time.monotonic()))
        next_upload=time.monotonic()+20
        tag='tracks-'+day
        if subprocess.run(['gh','release','view',tag],stdout=subprocess.DEVNULL).returncode:
            subprocess.run(['gh','release','create',tag,'--title','Observed paths '+day,'--notes','ADS-B observations from adsb.lol and MrAirspace under ODbL 1.0. See README.','--latest=false'],check=True)
        subprocess.run(['gh','release','upload',tag,*map(str,parts),'--clobber'],check=True)
        index[day]=hashes
        manifest.write_text(json.dumps(index,sort_keys=True,indent=1)+'\n')
        print('Published',day,flush=True)

if __name__=='__main__':publish(ROOT/'routez')
