import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from ultimate import backends

class JobTests(unittest.TestCase):
    def test_cancel_stops_process_and_releases_worker(self):
        job=backends.Job(); lines=[]; result=[]
        def work():
            try:
                job.run([sys.executable,'-u','-c','import subprocess,sys,time; subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"]); print("ready", flush=True); time.sleep(60)'], lines.append)
            except backends.JobCancelled:
                result.append('cancelled')
        thread=threading.Thread(target=work); thread.start()
        deadline=time.monotonic()+10
        while 'ready\n' not in lines and time.monotonic()<deadline: time.sleep(.05)
        self.assertIn('ready\n',lines)
        job.cancel(); thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(result,['cancelled'])
        self.assertIsNone(job._process)

    def test_progress_events_are_distinct_from_log(self):
        events=[]; logs=[]
        backends.Job().run([sys.executable,'-c','print("UT_PROGRESS|4|10|working")'],logs.append,progress=lambda *args: events.append(args))
        self.assertEqual(events,[(4.0,10.0,'working')])

    def test_windows_mount_error_explains_how_to_retry(self):
        job=backends.Job(); lines=[]
        script='import sys; print("error: Failed to create Python minor version link directory"); print("cause: os error 448"); sys.exit(2)'
        with self.assertRaisesRegex(RuntimeError, 'Start menu'):
            job.run([sys.executable, '-c', script], lines.append)
        self.assertIn('cause: os error 448', ''.join(lines))

    def test_nvidia_setup_installs_cuda_torch_into_pymss_only(self):
        command=backends.nvidia_setup_command()
        self.assertIn(str(backends.python_for('pymss')),command)
        self.assertIn('cu128',command)
        self.assertIn('torch==2.9.1',command)

    def test_installer_marker_moves_data_out_of_program_files(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); app=root/'app'; app.mkdir(); local=root/'local'
            self.assertEqual(backends.data_root(app,True,str(local)),app)
            (app/'installed.flag').touch()
            self.assertEqual(backends.data_root(app,True,str(local)),local/'UltimateTranscriber')
            self.assertEqual(backends.data_root(app,False,str(local)),app)

if __name__ == '__main__': unittest.main()
