import ctypes as c
from pathlib import Path
js=c.CDLL('/System/Library/Frameworks/JavaScriptCore.framework/JavaScriptCore')
p=c.c_void_p
js.JSGlobalContextCreate.restype=p
ctx=p(js.JSGlobalContextCreate(None))
js.JSStringCreateWithUTF8CString.restype=p
js.JSEvaluateScript.restype=p
code="""
var inputMock={},received
var outMock={sendMidi:function(d,b){received=JSON.parse(String.fromCharCode.apply(null,b.slice(6,-1)))}}
var values={mStart:{},mStop:{},mCycleActive:{},mRecord:{}}
var time={mPrimary:{mTransportLocator:{setTime:function(m,t){this.mOnChange({},m,t,'Bars+Beats')}},mCycleLocatorLeft:{},mCycleLocatorRight:{}},mSecondary:{mTransportLocator:{}}}
var pg={mHostAccess:{mTransport:{mTimeDisplay:time,mValue:values}},makeValueBinding:function(){return{setTypeDefault:function(){},setTypeToggle:function(){}}}}
var dev={mPorts:{makeMidiInput:function(){return inputMock},makeMidiOutput:function(){return outMock}},
makeDetectionUnit:function(){return this},detectPortPair:function(){return this},expectInputNameEquals:function(){return this},expectOutputNameEquals:function(){},
mMapping:{makePage:function(){return pg}},mSurface:{makeCustomValueVariable:function(n){return{setProcessValue:function(d,v){if(n=='cycle'){state.cycle=!!v;return}if(!v)return;if(n=='playing')state.playing=true;if(n=='stopped')state.playing=false;}}}}}
function require(){return{makeDeviceDriver:function(){return dev}}}
""" + Path(__file__).with_name('CN_Transport.js').read_text()+"""
var counter=1000000000
function check(ok){if(!ok)throw Error('check '+counter)}
function send(q){
 q.id=String(++counter)
 var s='CN6:'+JSON.stringify(q),b=[240,125]
 for(var i=0;i<s.length;i++)b.push(s.charCodeAt(i))
 b.push(247);inputMock.mOnSysex({},b);pg.mOnIdle({},{})
 check(received.id===q.id)
 return received
}
values.mRecord.mOnProcessValueChange({},{},0)
values.mStart.mOnProcessValueChange({},{},0)
values.mCycleActive.mOnProcessValueChange({},{},0)
time.mOnChangeTempoBPM({},{},120)
time.mPrimary.mTransportLocator.setTime({},'1.1.1.0')
check(send({op:'status'}).bpm===120)
check(send({op:'play'}).playing)
check(!send({op:'stop'}).playing)
check(send({op:'cycle',enabled:true}).cycle)
check(!send({op:'cycle',enabled:false}).cycle)
check(send({op:'locate',time:'5.1.1.0'}).position==='5.1.1.0')
check(send({op:'pass',begin:5,bars:8}).playing)
time.mPrimary.mTransportLocator.setTime({},'12.4.4.9');check(state.playing)
time.mPrimary.mTransportLocator.setTime({},'13.1.1.0');check(!state.playing&&state.result==='boundary')
check(send({op:'pass',begin:13,bars:16}).playing)
job.ping-=5000;pg.mOnIdle({},{});check(!state.playing&&state.result==='watchdog')
state.recording=true;check(send({op:'play'}).error)
true
"""
ex=p()
r=js.JSEvaluateScript(ctx,p(js.JSStringCreateWithUTF8CString(code.encode())),None,None,1,c.byref(ex))
if ex.value:
 js.JSValueToStringCopy.restype=p
 s=p(js.JSValueToStringCopy(ctx,ex,None))
 buf=c.create_string_buffer(1000)
 js.JSStringGetUTF8CString(s,buf,1000)
 raise Exception(buf.value)
print('JSCore OK')
