"""Windows native PC/SC transport. No simulated readers or host-side signing."""
import ctypes as c
from ctypes import wintypes as w
import os
import threading

DEFAULT_READER = os.environ.get('RELEASEPASS_READER', 'Oracle Java Card PCSC Reader 0')

class CardError(Exception):
    def __init__(self,code,sw=None):
        super().__init__(code); self.code=code; self.sw=sw

class IORequest(c.Structure): _fields_=[('protocol',w.DWORD),('length',w.DWORD)]

class PCSC:
    def __init__(self):
        if os.name!='nt': raise CardError('WINDOWS_PCSC_REQUIRED')
        self.dll=c.WinDLL('winscard.dll'); self.context=c.c_size_t(); self.handle=c.c_size_t(); self.protocol=w.DWORD()
        self.lock=threading.RLock(); self.reader=None
        f=self.dll
        f.SCardEstablishContext.argtypes=[w.DWORD,c.c_void_p,c.c_void_p,c.POINTER(c.c_size_t)]
        f.SCardListReadersW.argtypes=[c.c_size_t,w.LPCWSTR,w.LPWSTR,c.POINTER(w.DWORD)]
        f.SCardConnectW.argtypes=[c.c_size_t,w.LPCWSTR,w.DWORD,w.DWORD,c.POINTER(c.c_size_t),c.POINTER(w.DWORD)]
        f.SCardTransmit.argtypes=[c.c_size_t,c.POINTER(IORequest),c.c_void_p,w.DWORD,c.c_void_p,c.c_void_p,c.POINTER(w.DWORD)]
        f.SCardDisconnect.argtypes=[c.c_size_t,w.DWORD]
        f.SCardReleaseContext.argtypes=[c.c_size_t]
        f.SCardBeginTransaction.argtypes=[c.c_size_t]
        f.SCardEndTransaction.argtypes=[c.c_size_t,w.DWORD]
        self._check(f.SCardEstablishContext(0,None,None,c.byref(self.context)))

    @staticmethod
    def _check(result):
        code=result&0xffffffff
        if code:
            names={0x8010000c:'NO_CARD',0x80100017:'READER_UNAVAILABLE',0x80100009:'READER_NOT_FOUND',0x8010000b:'READER_BUSY',0x80100069:'CARD_REMOVED',0x80100068:'CARD_RESET',0x8010002e:'NO_READERS',0x8010001d:'PCSC_SERVICE_UNAVAILABLE',0x80100066:'CARD_UNRESPONSIVE'}
            raise CardError(names.get(code,f'PCSC_{code:08X}'))

    def readers(self):
        size=w.DWORD()
        result=self.dll.SCardListReadersW(self.context,None,None,c.byref(size))
        if result&0xffffffff==0x8010002e: return []
        self._check(result)
        buffer=c.create_unicode_buffer(size.value)
        self._check(self.dll.SCardListReadersW(self.context,None,buffer,c.byref(size)))
        return [name for name in buffer[:size.value].split('\0') if name]

    def connect(self,reader):
        with self.lock:
            self.disconnect()
            if reader not in self.readers(): raise CardError('READER_NOT_FOUND')
            # T=1 is required for the extended APDU capability gate.
            self._check(self.dll.SCardConnectW(self.context,reader,1,2,c.byref(self.handle),c.byref(self.protocol)))
            self.reader=reader

    def transmit(self,command):
        with self.lock:
            if not self.handle.value: raise CardError('NOT_CONNECTED')
            send=c.create_string_buffer(command); receive=c.create_string_buffer(8192); length=w.DWORD(len(receive))
            pci=IORequest(self.protocol.value,c.sizeof(IORequest))
            try:
                # Windows resets transactions idle for five seconds. Keep the
                # exclusive connection, but scope each transaction to one APDU.
                self._check(self.dll.SCardBeginTransaction(self.handle))
                self._check(self.dll.SCardTransmit(self.handle,c.byref(pci),send,len(command),None,receive,c.byref(length)))
                self._check(self.dll.SCardEndTransaction(self.handle,0))
            except CardError: self.disconnect(); raise
            if length.value<2: raise CardError('INVALID_CARD_RESPONSE')
            return receive.raw[:length.value]

    def disconnect(self):
        if self.handle.value:
            self.dll.SCardDisconnect(self.handle,1)  # reset card and authentication, preserve persistent data
        self.handle=c.c_size_t(); self.reader=None

    def close(self):
        self.disconnect()
        if self.context.value: self.dll.SCardReleaseContext(self.context); self.context=c.c_size_t()

def checked(response):
    sw=int.from_bytes(response[-2:],'big')
    if sw==0x9000: return response[:-2]
    if sw&0xfff0==0x63c0: raise CardError('PIN_INVALID',sw)
    raise CardError({0x6983:'CARD_BLOCKED',0x6984:'CARD_REVOKED_ON_CARD',0x6982:'PIN_REQUIRED',0x6985:'CARD_STATE_INVALID',0x6a82:'APPLET_NOT_FOUND',0x6a84:'STORAGE_FULL',0x6a85:'QUOTA_INSUFFICIENT',0x6a89:'PIN_REUSED',0x6700:'APDU_LENGTH_INVALID',0x6a80:'APDU_DATA_INVALID'}.get(sw,'CARD_REJECTED'),sw)
