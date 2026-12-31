"""Check the pinned Pixel 7 PPS module before a temporary, opt-in binding test."""
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
from phone162 import versions

PPS = '8af1dd3ab990aa5129f30c750ac2307e8d514ecbfb2cbcddb803ad17f1dc7b9c'
KERNEL = 'ed35cfb11930c8bf01b0fd050050545ec9c92dbc6c8e127ec6a91b858a4f5312'


def check(module, symvers):
    data = module.read_bytes()
    if hashlib.sha256(data).hexdigest() != PPS or hashlib.sha256(symvers.read_bytes()).hexdigest() != KERNEL:
        raise ValueError('unexpected PPS module or kernel')
    symbols = {v[1]:int(v[0],16) for v in map(str.split,symvers.read_text().splitlines())}
    imports = versions(data)
    if len(imports) != 17 or not imports.items() <= symbols.items():
        raise ValueError('CRC mismatch')
    return PPS


if __name__ == '__main__':
    print(check(Path(sys.argv[1]), Path(sys.argv[2])))
