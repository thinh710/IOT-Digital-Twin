"""Build or serve a local demo of the real widget and student feedback page."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIDGET = ROOT / 'thingsboard/widgets'
OUT = ROOT / 'preview'

DEMO = """
var start = Date.now() - 59 * 60000, frames = [], previous = {};
var processTelemetry = new Function('msg', 'metadata', 'msgType', __RULE__);
for (var minute = 0; minute < 60; minute++) {
    var timestamp = start + minute * 60000;
    var inputs = {temperature:25.2+Math.max(0,minute-45)*0.1,humidity:60,co2_ppm:620+minute*4,co2_valid:true,
        co2_source:'WOKWI_SIM',sensor_valid:true,rssi:-54,occupancy:minute<15?0:minute<35?12:3,
        total_entered:15,total_exited:12,ir_a_blocked:false,ir_b_blocked:false,counter_state:'IDLE',
        counter_errors:0,counter_needs_calibration:false,fan_state:minute>=15,fan_mode:minute<35?'AUTO':'MANUAL',
        light1_state:minute>=15 && minute<35,light2_state:minute>=15,light3_state:minute>=35,light4_state:false};
    var metadata = {ts:timestamp};
    ['heat_model_samples','anomaly_type','observed_state','recovery_count'].forEach(function(key){
        if(previous[key]!==undefined) metadata[key]=JSON.stringify({value:previous[key]});
    });
    previous = processTelemetry(inputs,metadata,'POST_TELEMETRY_REQUEST').msg;
    frames.push({ts:timestamp,values:previous});
}
var sample = Object.assign({}, previous);
var previewHttp = {
    get:function(url){
        return {subscribe:function(ok){
            var query = new URLSearchParams(url.split('?')[1]);
            var cutoff = Number(query.get('endTs')) - 1;
            var history = {};
            query.get('keys').split(',').forEach(function(key){
                for(var i=frames.length-1;i>=0;i--){
                    var frame=frames[i];
                    if(frame.ts<=cutoff && frame.values[key]!==undefined){
                        history[key]=[{ts:frame.ts,value:frame.values[key]}]; break;
                    }
                }
            });
            ok(history);
            return {unsubscribe:function(){}};
        }};
    },
    post:function(url,body){
        return {subscribe:function(ok){
            var timer=setTimeout(function(){
                var method=body.method;
                if(method==='resetPeopleCounter') Object.assign(sample,{occupancy:0,total_entered:0,total_exited:0,counter_errors:0,counter_needs_calibration:false});
                if(/^setLight[1-4]$/.test(method)) sample['light'+method.slice(-1)+'_state']=body.params;
                if(method==='setFan'){sample.fan_state=body.params;sample.fan_mode='MANUAL';}
                if(method==='setFanMode') sample.fan_mode=body.params;
                if(method) {frames.push({ts:Date.now(),values:Object.assign({},sample)}); updateSample();}
                ok({success:true});
            },120);
            return {unsubscribe:function(){clearTimeout(timer);}};
        }};
    }
};
var previewWidget={ctx:{$container:[document.querySelector('#widget')],settings:__SETTINGS__,
    $scope:{$injector:{get:function(){return previewHttp;}}},servicesMap:new Map([['http','http']]),data:[]}};
function updateSample(){
    sample.last_seen=Date.now();
    previewWidget.ctx.data=Object.keys(sample).map(function(key){return{dataKey:{name:key},data:[[Date.now(),sample[key]]]};});
    if(previewWidget.onDataUpdated) previewWidget.onDataUpdated();
}
updateSample();
setInterval(updateSample,5000);
"""


def render_page(feedback_url=''):
    html = (WIDGET / 'classroom.html').read_text(encoding='utf-8').replace(
        '__CLASSROOM_IMAGE__', '../assets/classroom-overview-v2.png')
    css = (WIDGET / 'classroom.css').read_text(encoding='utf-8')
    controller = (WIDGET / 'classroom.js').read_text(encoding='utf-8')
    rule = (ROOT / 'thingsboard/rule-scripts/process-telemetry.js').read_text(encoding='utf-8')
    settings = {'deviceId': 'preview', 'feedbackUrl': feedback_url,
                'sceneLighting': json.loads((WIDGET / 'lighting-layout.json').read_text(encoding='utf-8'))}
    stub = DEMO.replace('__RULE__', json.dumps(rule)).replace('__SETTINGS__', json.dumps(settings))
    return f"""<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Classroom A302 · Demo</title>
<style>body{{margin:0;background:#e9eff4;padding:clamp(8px,2vw,22px);font-family:Arial}}
#preview-label{{margin:0 auto 14px;max-width:1280px;color:#536c7a;font-size:12px}}
#widget{{max-width:1280px;margin:auto}}.cl-twin{{height:auto!important;overflow:visible!important}}</style>
<style>{css}</style>
<p id="preview-label">BẢN DEMO A302 · TELEMETRY MÔ PHỎNG</p>
<div id="widget">{html}</div>
<script>{stub}</script><script>new Function("self",{json.dumps(controller)})(previewWidget);previewWidget.onInit();</script>
</html>"""


def build():
    OUT.mkdir(exist_ok=True)
    (OUT / 'index.html').write_text(render_page(), encoding='utf-8')


def create_demo(base, database):
    from flask import Flask, send_file
    from werkzeug.middleware.dispatcher import DispatcherMiddleware

    sys.path.insert(0, str(ROOT))
    from feedback.app import create_app

    feedback_url = base.rstrip('/') + '/gop-y'
    page = render_page(feedback_url)
    viewer = Flask(__name__, static_folder=None)
    viewer.add_url_rule('/', 'demo', view_func=lambda: page)
    viewer.add_url_rule('/assets/classroom-overview-v2.png', 'classroom_image',
                        view_func=lambda: send_file(ROOT / 'assets/classroom-overview-v2.png'))
    feedback = create_app(database, feedback_url, base)
    return DispatcherMiddleware(viewer, {'/gop-y': feedback})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve', action='store_true')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8082)
    parser.add_argument('--public-url', help='Demo origin reachable from the phone, e.g. http://192.168.1.12:8082')
    args = parser.parse_args()
    if not args.serve:
        build()
        print(f'Preview ready: {OUT / "index.html"}')
        return

    from waitress import serve

    base = (args.public_url or f'http://{args.host}:{args.port}').rstrip('/')
    demo = create_demo(base, OUT / 'demo-feedback.sqlite3')
    print(f'Dashboard demo: {base}/ | Student feedback: {base}/gop-y/', flush=True)
    serve(demo, host=args.host, port=args.port)


if __name__ == '__main__':
    main()
