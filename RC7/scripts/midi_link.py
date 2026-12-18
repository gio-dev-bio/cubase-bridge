import ctypes as C
import platform,json,queue,secrets,threading,time
U=C.c_uint32
P=C.c_void_p
READ=C.CFUNCTYPE(None,P,P,P)
ARM=platform.machine()=='arm64'
PREFIX=b'\xf0\x7dCN6:'
def checked(result):
    if result: raise RuntimeError('CoreMIDI OSStatus '+str(result))
class Link:
    def __init__(self):
        self.responses=queue.Queue(64)
        self.lock=threading.Lock()
        self.m=C.CDLL('/System/Library/Frameworks/CoreMIDI.framework/CoreMIDI')
        cf=C.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        cf.CFStringCreateWithCString.argtypes=[P,C.c_char_p,U]
        cf.CFStringCreateWithCString.restype=P
        self.m.MIDIClientCreate.argtypes=[P,P,P,C.POINTER(U)]
        self.m.MIDISourceCreate.argtypes=[U,P,C.POINTER(U)]
        self.m.MIDIDestinationCreate.argtypes=[U,P,READ,P,C.POINTER(U)]
        self.m.MIDIPacketListInit.argtypes=[P]
        self.m.MIDIPacketListAdd.argtypes=[P,C.c_ulong,P,C.c_uint64,C.c_ulong,C.c_char_p]
        self.m.MIDIReceived.argtypes=[U,P]
        cf.CFRelease.argtypes=[P]
        self.client,self.src,self.dst=U(),U(),U()
        self.cb=READ(self.read)
        self.partial=bytearray()
        def create(fn,name,*params):
            s=P(cf.CFStringCreateWithCString(None,name.encode(),0x08000100))
            try: checked(fn(*[s if x=='name' else x for x in params]))
            finally: cf.CFRelease(s)
        create(self.m.MIDIClientCreate,'CN6','name',None,None,C.byref(self.client))
        try:
            create(self.m.MIDISourceCreate,'CN6 Commands',self.client,'name',C.byref(self.src))
            create(self.m.MIDIDestinationCreate,'CN6 Feedback',self.client,'name',self.cb,None,C.byref(self.dst))
        except Exception:
            self.m.MIDIClientDispose(self.client)
            raise
        self.m.MIDIPacketListInit.restype=P
        self.m.MIDIPacketListAdd.restype=P
    def read(self,ptr,*args):
        try:
            start=ptr+4
            for _ in range(U.from_address(ptr).value):
                length=C.c_uint16.from_address(start+8).value
                self.feed(C.string_at(start+10,length))
                start+=10+length
                if ARM: start=(start+3)&~3
        except Exception: return
    def feed(self,data):
        for x in data:
            if x==240:self.partial=bytearray([x])
            elif x==247:
                msg=bytes(self.partial)
                self.partial.clear()
                if msg.startswith(PREFIX):
                    try:self.responses.put_nowait(json.loads(msg[len(PREFIX):]))
                    except (ValueError,queue.Full):pass
            elif x<128 and len(self.partial)<2048:self.partial.append(x)
    def request(self,op='status',**kw):
        with self.lock:
            nonce=secrets.token_hex(5)
            data=PREFIX+json.dumps(dict(id=nonce,op=op,**kw),separators=(',',':')).encode()+b'\xf7'
            buf=C.create_string_buffer(1024)
            cur=P(self.m.MIDIPacketListInit(buf))
            if not self.m.MIDIPacketListAdd(buf,C.c_ulong(len(buf)),cur,C.c_uint64(0),C.c_ulong(len(data)),data):
                raise RuntimeError('Pacchetto MIDI troppo grande')
            checked(self.m.MIDIReceived(self.src,buf))
            end=time.monotonic()+1.6
            while time.monotonic()<end:
                try:r=self.responses.get(timeout=max(.001,end-time.monotonic()))
                except queue.Empty:break
                if isinstance(r,dict) and r.get('id')==nonce:
                    if r.get('error'):raise RuntimeError(r['error'])
                    return r
            raise RuntimeError('Nessuna risposta CN6. Verifica MIDI Remote, porte CN6 e progetto aperto. Controlla lo stato prima di riprovare.')
