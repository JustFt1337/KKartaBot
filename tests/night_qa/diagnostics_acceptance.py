"""Independent W2.6 eligibility checks; temporary synthetic DB and Local only."""
import asyncio
from kk.protocol import Error
from kk.pipeline import Local
from kk.telegram_w26 import Documents,latest,render
from tests.test_telegram_w26 import Diagnostics

async def run():
    count=0
    for name in ('device-unpaired','license-generation-changed','same-uid-chat-link-rotated','foreign-owner','expired-in-formatter'):
        f=Diagnostics();f.setUp()
        try:
            f.post()
            ref=latest(f.db,101,'p0')['ref']
            def adjust(data):
                with f.db.tx() as c:
                    if name=='device-unpaired':
                        c.execute("DELETE FROM devices WHERE did='d0'")
                    elif name=='license-generation-changed':
                        c.execute("UPDATE licenses SET generation=generation+1 WHERE uid='u0'")
                    elif name=='same-uid-chat-link-rotated':
                        c.execute("UPDATE identities SET verified=verified+1 WHERE uid='u0' AND kind='telegram'")
                    elif name=='expired-in-formatter':
                        c.execute("UPDATE w_incident SET expires=? WHERE pid='p0'",(f.now,))
                    elif name=='foreign-owner':
                        raise AssertionError("foreign-owner check reached renderer")
                return render(data)
            try:await Documents(f.db,f.sink,adjust).send(202 if name=='foreign-owner' else 101,ref,500)
            except Error as e:assert e.status in {403,404,409}, (name,e.status)
            else:raise AssertionError(name)
            assert not f.sink.documents and f.sink.count==0
            count+=1
        finally:f.doCleanups()
    class UnknownLocal(Local):
        def __init__(self):
            super().__init__();self.attempts=0
        async def document(self, *args):
            self.attempts+=1
            raise TimeoutError("synthetic transport result unknown")
    f=Diagnostics();f.setUp()
    try:
        f.post()
        ref=latest(f.db,101,'p0')['ref']
        sink=UnknownLocal()
        try:await Documents(f.db,sink).send(101,ref,500)
        except TimeoutError:pass
        else:raise AssertionError("unexpected acknowledgement")
        for update_id in (500,501):
            try:await Documents(f.db,sink).send(101,ref,update_id)
            except Error as e:assert e.status in {404,409}
            else:raise AssertionError("unknown attempt was reused")
        f.post() # replayed device receipt must not make new callback available
        assert latest(f.db,101,'p0') is None and sink.attempts==1
        count+=1
    finally:f.doCleanups()
    print("PASS",count,"independent W2.6 eligibility and ambiguous-outcome checks")
if __name__=="__main__":asyncio.run(run())
