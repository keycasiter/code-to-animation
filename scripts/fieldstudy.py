"""Offline first-view collection. A receipt is a self-report, never proof of identity."""

from pathlib import Path
import base64
import argparse
import json
import re
import importlib.util


def audience():
    spec = importlib.util.spec_from_file_location(
        "audience", Path(__file__).with_name("audience.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def collect(spec, rows):
    responses = []
    for row in rows:
        if (
            not isinstance(row, dict)
            or set(row)
            != set(spec) | {"viewer", "device", "answer", "frame", "completed"}
            or any(row[k] != v for k, v in spec.items())
            or row["completed"] is not True
        ):
            raise ValueError("wrong question, cut or incomplete viewing")
        if not isinstance(row["viewer"], str) or not re.fullmatch(
            "[A-Z0-9]{4,12}", row["viewer"]
        ):
            raise ValueError("invalid anonymous code")
        if row["device"] not in ("mobile", "desktop", "other"):
            raise ValueError("invalid device")
        responses.append(row)
    result = audience().summarize(dict(spec, responses=responses))
    result["human_verified"] = False
    return result


def page(spec, media=b""):
    return """<!DOCTYPE html><html lang="zh"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>首看记录</title>
<style>body{background:#112534;color:#fff5db;font:18px/1.6 system-ui;margin:5vh auto;width:min(90%,850px)}video{width:100%;max-height:55vh}button,input,select,textarea{font:inherit;padding:8px;border-radius:6px;border:none;margin:6px}button{background:#ffbd77}textarea{display:block;width:90%}</style>
<h2>首看记录</h2><p>请独立观看一次。回答仅保存在本地。请勿填写真实姓名或联系方式。</p>
<button id="go">开始播放</button><span id="note"></span><video id="v" playsinline preload="metadata" src="data:video/mp4;base64,MEDIA_BYTES"></video>
<form hidden id="reply"><h3 id="q"></h3><textarea id="answer" required maxlength="600" rows="3"></textarea>
<label>最关键的时刻（估计秒数）<input id="sec" type="number" min="0" step="0.01" required></label><br>
<label>匿名代号<input id="code" required pattern="[A-Z0-9]{4,12}" placeholder="4 至 12 位大写字母或数字"></label>
<select id="device" required><option value="">设备</option><option value="mobile">手机或平板</option><option value="desktop">电脑</option><option value="other">其他设备</option></select>
<button>保存答卷</button></form>
<script>
const spec=SPEC_JSON, $=id=>document.getElementById(id), v=$('v');
let started=false,invalid=false,done=false;
function fail(){invalid=true;v.pause();$('note').textContent="播放异常或发生跳转，本次记录无效。";$('reply').hidden=true}
v.onseeking=v.onratechange=v.onerror=fail;
$('go').onclick=async()=>{if(invalid||started)return;started=true;$('go').hidden=true;try{await v.play()}catch{fail()}};
v.onended=()=>{
 if(invalid||!started||v.played.length!==1||v.played.start(0)>.05||v.played.end(0)<v.duration-.1)return fail();
 done=true;v.hidden=true;$('q').textContent=spec.task;$('reply').hidden=false;
 $('sec').max=Math.floor(v.duration*100)/100;
};
$('reply').onsubmit=e=>{
 e.preventDefault();if(!done||invalid||!$('answer').value.trim())return;
 const row={...spec,completed:true,viewer:$('code').value,device:$('device').value,answer:$('answer').value.trim(),frame:Math.min(spec.frames-1,Math.floor(Number($('sec').value)*spec.frames/v.duration))};
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(row)],{type:'application/json'}));a.download=row.viewer+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
};
</script></html>""".replace(
        "MEDIA_BYTES", base64.b64encode(media).decode("ascii")
    ).replace("SPEC_JSON", json.dumps(spec, ensure_ascii=False).replace("<", "\\u003c"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("responses", nargs="*", type=Path)
    parser.add_argument("--init")
    args = parser.parse_args()
    root = args.folder
    media = (root / "clip.mp4").read_bytes()
    stamp = audience().identity(root / "clip.mp4")
    config = root / "study.json"
    html = root / "index.html"
    if args.init is not None:
        if args.responses or html.exists() or not args.init.strip():
            parser.error("use an empty study and a question")
        with config.open("x", encoding="utf8") as f:
            json.dump(dict(stamp, task=args.init), f, ensure_ascii=False)
        html.write_text(page(dict(stamp, task=args.init), media), encoding="utf8")
    spec = json.loads(config.read_text(encoding="utf8"))
    if any(spec[k] != v for k, v in stamp.items()) or html.read_text(
        encoding="utf8"
    ) != page(spec, media):
        parser.error("study changed")
    print(
        json.dumps(
            collect(
                spec, [json.loads(p.read_text(encoding="utf8")) for p in args.responses]
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
