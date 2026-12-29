"""Read bounded JSON requests from the local proxy. No trailers or extensions."""
from store import require

def read_body(headers,stream,limit):
    enc=headers.get_all('Transfer-Encoding',[])
    lengths=headers.get_all('Content-Length',[])
    if not enc:
        require(len(lengths)<=1)
        n=int(lengths[0]) if lengths else 0
        require(0<=n<=limit)
        data=stream.read(n)
        require(len(data)==n)
        return data
    require(not lengths and len(enc)==1 and enc[0].lower()=='chunked')
    buf=bytearray()
    for _ in range(4096):
        line=stream.readline(20)
        require(line.endswith(b'\r\n') and len(line)>2 and
                all(c in b'0123456789abcdefABCDEF' for c in line[:-2]))
        n=int(line[:-2],16)
        require(n<=limit-len(buf))
        block=stream.read(n)
        require(len(block)==n and stream.read(2)==b'\r\n')
        if not n:return bytes(buf)
        buf.extend(block)
    require(False)
