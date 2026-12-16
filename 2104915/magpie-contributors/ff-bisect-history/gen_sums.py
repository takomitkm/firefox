import hashlib
import os

# Regenerate SHA256SUMS.txt in this directory, relative paths, forward slashes.
# Skip only THIS directory's own SHA256SUMS.txt; subdir sums files are covered
# (they are themselves listed, as the original did).
out = []
for root, dirs, files in os.walk('.'):
    dirs.sort()
    for fn in sorted(files):
        if fn == 'SHA256SUMS.txt' and os.path.normpath(root) == '.':
            continue
        p = os.path.join(root, fn)
        h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
        rel = os.path.normpath(p).replace('\\', '/')
        out.append(f'{h}  {rel}')
with open('SHA256SUMS.txt', 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(out) + '\n')
print('wrote', len(out), 'entries')
