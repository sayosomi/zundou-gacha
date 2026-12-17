"""Exercise the page's duration controls in headless Chrome with no external data."""

import contextlib
import functools
import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAC_CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
CHROME = os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or (
    str(MAC_CHROME) if MAC_CHROME.is_file() else None
)

INIT = """
<script>
localStorage.setItem('zundou-settings',JSON.stringify({diff:[],duration:'3to4',favOnly:false}));
localStorage.setItem('zundou-favorites',JSON.stringify(['first','third']));
</script>
"""

CHECKS = r"""
<script>
(async()=>{
  const wait=ms=>new Promise(r=>setTimeout(r,ms));
  const ensure=(value,message)=>{if(!value)throw Error(message);};
  const count=()=>Number(document.querySelector('#count').textContent.match(/(\d+)本/)?.[1]);
  const value=id=>document.getElementById(id).value;
  const input=(control,newValue)=>{
    control.value=newValue;
    control.dispatchEvent(new Event('input',{bubbles:true}));
  };
  try{
    for(let n=0;n<40&&count()!==2;n++)await wait(25);
    const lower=document.querySelector('input[aria-label="最短再生時間"]');
    const upper=document.querySelector('input[aria-label="最長再生時間"]');
    const reset=document.querySelector('#resetDuration');
    ensure(lower&&upper,'accessible lower and upper controls');
    ensure(count()===2,'legacy 3–4 minutes excludes 180 and 241 while accepting 181 and 240');
    ensure(value('durationMinText')==='3:01'&&value('durationMaxText')==='4:00','visible exact limits');
    ensure(lower.min==='180'&&upper.max==='241','scale uses the actual catalogue');
    ensure(lower.getAttribute('aria-valuetext')==='3分1秒','spoken lower limit');
    ensure(!document.querySelector('main').textContent.includes('ボタンを押すだけ。'),'requested intro removed');
    ensure(!document.querySelector('#result').textContent.includes('キャストボタン'),'requested youtube note removed');
    input(lower,180);
    ensure(count()===3&&lower.value==='180','inclusive lower bound');
    input(upper,241);
    ensure(count()===4&&upper.value==='241','inclusive upper bound');
    input(upper,181);
    input(lower,240);
    ensure(lower.value==='181'&&upper.value==='181'&&count()===1,'lower thumb cannot cross upper');
    input(upper,180);
    ensure(lower.value==='181'&&upper.value==='181'&&count()===1,'upper thumb cannot cross lower');
    ensure(upper.getAttribute('aria-valuemin')==='181','spoken minimum follows lower thumb');
    reset.click();
    ensure(count()===4&&reset.disabled,'reset returns to the complete duration range');
    ensure(value('durationMinText')==='3:00'&&value('durationMaxText')==='4:01','reset displays actual endpoints');
    const track=document.querySelector('.duration-track');
    const bounds=track.getBoundingClientRect();
    ensure(document.elementFromPoint(bounds.left,bounds.y+3)===lower,'left thumb is hit-testable');
    ensure(document.elementFromPoint(bounds.right,bounds.y+3)===upper,'right thumb is hit-testable');
    document.querySelector('#durationRange').dispatchEvent(new MouseEvent('click',{
      bubbles:true,clientX:Math.round(bounds.left+bounds.width*0.75)
    }));
    ensure(upper.valueAsNumber>180&&upper.valueAsNumber<241&&count()===2,'track click moves the nearer thumb');
    reset.click();
    document.querySelector('#favOnly').click();
    ensure(count()===2,'favorites remain available after reset');
    ensure(localStorage.getItem('zundou-favorites')==='["first","third"]','saved favorites not overwritten');
    const settings=JSON.parse(localStorage.getItem('zundou-settings'));
    ensure(settings.duration.min===null&&settings.duration.max===null&&settings.favOnly,'numeric range and other settings persist');
    document.documentElement.dataset.durationTest='pass';
  }catch(error){
    document.documentElement.dataset.durationTest='fail';
    document.documentElement.dataset.failure=error.message;
  }
})();
</script>
"""


class SilentHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


class DurationSliderTests(unittest.TestCase):
    @unittest.skipUnless(CHROME, "Chrome is required for the browser control test")
    def test_duration_controls_against_live_page(self):
        with tempfile.TemporaryDirectory() as path, contextlib.ExitStack() as cleanup:
            folder = Path(path)
            source = (ROOT / "index.html").read_text(encoding="utf-8")
            (folder / "index.html").write_text(
                source.replace("<body>", "<body>\n" + INIT).replace("</body>", CHECKS + "\n</body>"),
                encoding="utf-8",
            )
            data = [
                {"youtubeId": video_id, "durationSec": duration, "title": video_id, "difficulty": None}
                for video_id, duration in (("first", 180), ("second", 181), ("third", 240), ("fourth", 241))
            ]
            (folder / "videos.json").write_text(json.dumps(data), encoding="utf-8")
            handler = functools.partial(SilentHandler, directory=folder)
            server = cleanup.enter_context(http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            cleanup.callback(server.shutdown)
            url = f"http://127.0.0.1:{server.server_port}/"
            result = subprocess.run(
                [
                    CHROME, "--headless", "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
                    f"--user-data-dir={folder / 'profile'}",
                    "--virtual-time-budget=5000", "--dump-dom", url,
                ],
                capture_output=True, text=True, timeout=30, check=True,
            )
            first_html_tag = next((line for line in result.stdout.splitlines() if "<html " in line), "")
            self.assertIn('data-duration-test="pass"', first_html_tag, first_html_tag or result.stderr)


if __name__ == "__main__":
    unittest.main()
