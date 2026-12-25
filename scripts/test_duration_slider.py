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
if(!sessionStorage.getItem('duration-test-reloading')){
  localStorage.setItem('zundou-settings',JSON.stringify({diff:[],duration:'3to4',favOnly:false,autoplay:false}));
  localStorage.setItem('zundou-favorites',JSON.stringify(['first','third']));
}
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
    const reloaded=sessionStorage.getItem('duration-test-reloading')==='yes';
    for(let n=0;n<40&&count()!==(reloaded?1:4);n++)await wait(25);
    const style=(selector,property)=>getComputedStyle(document.querySelector(selector))[property];
    const luminance=color=>color.match(/\d+/g).map(Number).slice(0,3).reduce((sum,value,i)=>{
      const channel=value/255;
      return sum+[0.2126,0.7152,0.0722][i]*(channel<=0.04045?channel/12.92:((channel+0.055)/1.055)**2.4);
    },0);
    const contrast=(first,second)=>{
      const a=luminance(first),b=luminance(second);
      return (Math.max(a,b)+0.05)/(Math.min(a,b)+0.05);
    };
    const heading=document.querySelector('header h1');
    ensure(heading?.textContent==='ずんどうガチャ（非公式）'&&document.title===heading.textContent,'visible unofficial title and matching tab title');
    ensure(heading.querySelector('a')?.href==='https://youtube.com/@zundo-ch','channel link preserved in heading');
    const fallback=document.querySelector('header #subscribeFallback');
    ensure(fallback?.href==='https://youtube.com/@zundo-ch'&&fallback.getClientRects().length,
      'channel link usable when external scripts are blocked');
    ensure(!document.querySelector('header iframe'),'no widget when external scripts are blocked');
    const surface=style('.card','backgroundColor');
    ensure(style('body','backgroundColor')==='rgb(250, 244, 237)'&&surface==='rgb(255, 250, 243)','Dawn base and surface');
    ensure(contrast(style('body','color'),style('body','backgroundColor'))>=4.5,'base text contrast');
    ensure(contrast(style('footer','color'),style('body','backgroundColor'))>=4.5,'footer text contrast');
    ensure(contrast(style('.primary','color'),style('.primary','backgroundColor'))>=4.5,'primary button contrast');
    ensure(contrast(style('.duration-values','color'),surface)>=4.5,'duration label contrast');
    ensure(contrast(style('.duration-reset','color'),surface)>=4.5,'reset link contrast');
    ensure(style('.player','backgroundColor')==='rgb(0, 0, 0)','black media letterboxing preserved');
    ensure(document.documentElement.scrollWidth<=innerWidth,'no horizontal overflow');
    if(window.parent!==window)ensure(innerWidth===320,'narrow viewport rendered at 320 CSS px');
    const lower=document.querySelector('input[aria-label="最短運動時間"]');
    const upper=document.querySelector('input[aria-label="最長運動時間"]');
    const reset=document.querySelector('#resetDuration');
    ensure(lower&&upper,'accessible lower and upper controls');
    if(reloaded){
      ensure(count()===1,'all three saved filters still apply after reloading');
      ensure(lower.value==='181'&&upper.value==='240','both saved time limits restored after reload');
      ensure(document.querySelector('.chip[data-v="3"]').getAttribute('aria-pressed')==='true','saved difficulty restored after reload');
      ensure(document.querySelector('#favOnly').checked,'saved favorites-only control restored after reload');
      ensure(localStorage.getItem('zundou-favorites')==='["first","third"]','both favorite IDs restored after reload');
      ensure(!document.querySelector('#autoplay').checked,'saved autoplay-off preference restored after reload');
      document.querySelector('#draw').click();
      const query=new URL(document.querySelector('#yt').src).searchParams;
      ensure(query.get('autoplay')==='0','drawn video starts paused when autoplay is off');
      ensure(!query.has('start')&&!query.has('end')&&!document.querySelector('#exerciseOnly').checked,'full-playback preference is restored');
    }else{
      ensure(count()===4&&reset.disabled,'legacy total-length range resets instead of being reinterpreted');
      ensure(value('durationMinText')==='3:00'&&value('durationMaxText')==='4:01','scale uses exercise lengths, not total lengths');
      ensure(lower.min==='180'&&upper.max==='241','scale uses the actual catalogue');
      input(lower,181);input(upper,240);
      ensure(count()===2,'exercise-time range excludes 180 and 241 while accepting 181 and 240');
      ensure(value('durationMinText')==='3:01'&&value('durationMaxText')==='4:00','visible exact limits');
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
      ensure(settings.duration.min===null&&settings.duration.max===null&&settings.durationBasis==='exercise'&&settings.favOnly,'numeric range and other settings persist');
      input(lower,181);
      input(upper,240);
      document.querySelector('.chip[data-v="2"]').click();
      ensure(count()===0,'difficulty and favorites filter work together');
      document.querySelector('.chip[data-v="2"]').click();
      document.querySelector('.chip[data-v="3"]').click();
      ensure(count()===1,'all filter categories applied together');
      const playerQuery=()=>new URL(document.querySelector('#yt').src).searchParams;
      document.querySelector('#draw').click();
      ensure(playerQuery().get('start')==='8'&&playerQuery().get('end')==='248','exercise chapter passed to official player');
      ensure(document.querySelector('#openApp').href==='https://www.youtube.com/watch?v=third','external YouTube link keeps full video');
      ensure(document.querySelector('#meta').textContent.includes('運動時間 4:00'),'exercise length is displayed');
      ensure(document.querySelector('#meta').textContent.includes('0:08〜4:08'),'exercise interval is displayed');
      document.querySelector('#exerciseOnly').click();
      ensure(!playerQuery().has('start')&&!playerQuery().has('end')&&playerQuery().get('autoplay')==='0','full playback can be restored without surprise autoplay');
      document.querySelector('#exerciseOnly').click();
      reset.click();
      document.querySelector('.chip[data-v="3"]').click();
      document.querySelector('#draw').click();
      ensure(document.querySelector('#title').textContent==='first'&&document.querySelector('#exerciseOnlyOption').hidden&&!playerQuery().has('start'),'unmarked video remains playable in full');
      ensure(document.querySelector('#meta').textContent.includes('区間を特定できないため全編'),'unmarked playback explains why it starts at zero');
      document.querySelector('#favOnly').click();
      input(lower,181);input(upper,181);
      document.querySelector('#draw').click();
      ensure(playerQuery().get('start')==='219'&&!playerQuery().has('end'),'start-only passes no end to YouTube');
      ensure(document.querySelector('#exerciseOnlyLabel').textContent==='オープニングだけスキップ','start-only option is accurately labelled');
      ensure(document.querySelector('#meta').textContent.includes('3:39から最後まで再生'),'start-only metadata explains playback');
      ensure(document.querySelector('#meta').textContent.includes('エンディング不明のため目安'),'unknown ending is labelled as an estimate');
      document.querySelector('#exerciseOnly').click();
      ensure(!playerQuery().has('start')&&!playerQuery().has('end')&&playerQuery().get('autoplay')==='0','start-only can restore full playback');
      document.querySelector('#exerciseOnly').click();
      document.querySelector('#favOnly').click();
      input(upper,240);
      document.querySelector('.chip[data-v="3"]').click();
      document.querySelector('#draw').click();
      document.querySelector('#exerciseOnly').click();
      sessionStorage.setItem('duration-test-reloading','yes');
      location.reload();
      return;
    }
    document.documentElement.dataset.durationTest='pass';
  }catch(error){
    document.documentElement.dataset.durationTest='fail';
    document.documentElement.dataset.failure=error.message;
  }
  if(window.parent!==window){
    const {durationTest,failure}=document.documentElement.dataset;
    parent.postMessage({durationTest,failure},location.origin);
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
        for viewport in ("desktop", "narrow"):
            with self.subTest(viewport=viewport):
                self.check_page(viewport)

    def check_page(self, viewport):
        with tempfile.TemporaryDirectory() as path, contextlib.ExitStack() as cleanup:
            folder = Path(path)
            source = (ROOT / "index.html").read_text(encoding="utf-8")
            (folder / "index.html").write_text(
                source.replace(
                    "<head>",
                    "<head>\n<meta http-equiv=\"Content-Security-Policy\" content=\"script-src 'unsafe-inline'; frame-src 'none'\">",
                ).replace("<body>", "<body>\n" + INIT).replace("</body>", CHECKS + "\n</body>"),
                encoding="utf-8",
            )
            data = [
                {"youtubeId": video_id, "durationSec": duration, "title": video_id, "difficulty": difficulty}
                for video_id, duration, difficulty in (
                    ("first", 180, None), ("second", 400, 2), ("third", 500, 3), ("fourth", 241, 3)
                )
            ]
            data[1]['exerciseSegment'] = {'startSec': 219}
            data[2]['exerciseSegment'] = {'startSec': 8, 'endSec': 248}
            (folder / "videos.json").write_text(json.dumps(data), encoding="utf-8")
            handler = functools.partial(SilentHandler, directory=folder)
            server = cleanup.enter_context(http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            cleanup.callback(server.shutdown)
            url = f"http://127.0.0.1:{server.server_port}/"
            if viewport == "narrow":
                (folder / "narrow.html").write_text(
                    '<!doctype html><html><body><script>'
                    'addEventListener("message", e => {'
                    'if(e.origin!==location.origin||e.source!==document.querySelector("iframe").contentWindow'
                    '||!["pass","fail"].includes(e.data?.durationTest))return;'
                    'document.documentElement.dataset.durationTest=e.data.durationTest;'
                    'if(e.data.failure)document.documentElement.dataset.failure=e.data.failure;'
                    '});</script><iframe title="narrow preview" src="/" width="320" height="800"></iframe></body></html>',
                    encoding="utf-8",
                )
                url += "narrow.html"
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
