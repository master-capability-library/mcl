"""Restore a verified gzip backup without overwriting an existing database."""
import argparse,gzip,hashlib,sqlite3
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('backup',type=Path);p.add_argument('output',type=Path);p.add_argument('expected_sha256');p.add_argument('--limit-gib',type=float,default=3.0,help='maximum restored size (F02-002)');a=p.parse_args();h=hashlib.sha256();limit=int(a.limit_gib*1024**3);total=0
 # Exclusive create prevents overwrite (FileExistsError, output untouched).
 # F02-002 hardening: any other failure renames the output to <output>.unverified, kept for
 # diagnosis, so a partial or mismatching file can never be mistaken for a verified restore.
 try:
  with gzip.open(a.backup,'rb') as src,a.output.open('xb') as dst:
   while chunk:=src.read(1024*1024):
    total+=len(chunk)
    if total>limit:raise ValueError('expansion limit')
    h.update(chunk);dst.write(chunk)
 except FileExistsError:
  raise
 except BaseException:
  _quarantine(a.output);raise
 try:
  if h.hexdigest()!=a.expected_sha256.lower():raise ValueError('digest mismatch; do not use output')
  c=sqlite3.connect(a.output.resolve().as_uri()+'?mode=ro',uri=True)
  try:ok=c.execute('pragma integrity_check').fetchone()[0]=='ok' and c.execute('pragma foreign_key_check').fetchone() is None
  finally:c.close()  # Windows: the file must be closed before it can be renamed
  if not ok:raise ValueError('database integrity failed')
 except BaseException:
  _quarantine(a.output);raise
 print('Verified restored database:',a.output)

def _quarantine(path):
 if path.exists():
  target=path.with_name(path.name+'.unverified')
  if target.exists():raise FileExistsError(f'{target} already exists; restored file left at {path}')
  path.replace(target)

if __name__=='__main__':main()
