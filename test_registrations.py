import datetime as dt
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import index,registrations

class RegistryTests(unittest.TestCase):
    def test_preserve_and_reject_conflicts(self):
        day=dt.date(2026,12,11)
        old={'ABC001':('N123AA','B738')}
        world={'ABC001':('N123AA','B739'),'ABC002':('N222AA','E170'),'ABC003':('N123AA','B738')}
        faa={'ABC002':('N222AA','E75L',day),'ABC004':('N350CD','E75L',day)}
        self.assertEqual(registrations.merge(old,(day,world),faa),{'ABC004':('N350CD','E75L',day,'FAA')})

    def test_date_limits_and_repairs(self):
        day=dt.date(2026,12,11)
        with patch.object(index,'supplements',[['A3E503','N350CD','E75L','2026-07-28','2026-12-31','FAA']]), tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            self.assertNotIn('A3E503',index.additions('2026-07-27'))
            self.assertNotIn('A3E503',index.additions('2027-01-01'))
            self.assertEqual(index.additions(day)['A3E503'],('N350CD','E75L'))
            (folder/f'{day}.zip').touch()
            latest=day+dt.timedelta(days=2)
            self.assertEqual(index.repairs(folder,folder,latest),[day])
            path=folder/f'{day}.csv'
            path.write_text('A3E503\n')
            self.assertEqual(index.repairs(folder,folder,latest),[day])
            path.write_text('A3E503,N350CD,E75L\n')
            self.assertEqual(index.repairs(folder,folder,latest),[])
