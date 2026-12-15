from pathlib import Path


f=Path('src/mm/shmem.c')
s=f.read_text()
oh=Path('../openharmony/kernel/linux/linux-6.6/mm/shmem.c').read_text()
start='static const struct xattr_handler shmem_user_xattr_handler = {'
marker='static const struct xattr_handler *shmem_xattr_handlers[] = {'
assert start not in s and s.count(marker)==1 and s.count('&shmem_trusted_xattr_handler,')==1
block=oh[oh.index(start):oh.index(marker,oh.index(start))]
f.write_text(s.replace(marker,block+marker).replace('&shmem_trusted_xattr_handler,','&shmem_trusted_xattr_handler,\n\t&shmem_user_xattr_handler,'))
