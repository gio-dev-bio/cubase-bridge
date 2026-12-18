var api = require('midiremote_api_v1')
var driver = api.makeDeviceDriver('CN','Transport','CN')
var input = driver.mPorts.makeMidiInput('Commands')
var output = driver.mPorts.makeMidiOutput('Feedback')
driver.makeDetectionUnit().detectPortPair(input,output).expectInputNameEquals('CN6 Commands').expectOutputNameEquals('CN6 Feedback')
var page = driver.mMapping.makePage('Transport')
var host = page.mHostAccess.mTransport
var display = host.mTimeDisplay
var primary = display.mPrimary
var state = {}, pending = null, job = null, last = ''
function bind(name, value) {
    var control = driver.mSurface.makeCustomValueVariable(name)
    var binding=page.makeValueBinding(control,value)
    if(name==='cycle')binding.setTypeDefault()
    else binding.setTypeToggle()
    value.mOnProcessValueChange = function(d,m,v){state[name]=v>0.5}
    return control
}
var start = bind('playing',host.mValue.mStart)
var stop = bind('stopped',host.mValue.mStop)
var cycle = bind('cycle',host.mValue.mCycleActive)
host.mValue.mRecord.mOnProcessValueChange=function(d,m,v){state.recording=v>0.5}
function pulse(c,d){c.setProcessValue(d,1);c.setProcessValue(d,0)}
function watch(obj,k){
    obj.mOnChange=function(d,m,t,f){
        state[k]=t
        if(k==='position'){
            state.format=f
            guard(d)
        }
    }
}
watch(primary.mTransportLocator,'position')
watch(primary.mCycleLocatorLeft,'left')
watch(primary.mCycleLocatorRight,'right')
watch(display.mSecondary.mTransportLocator,'secondary')
display.mOnChangeTempoBPM=function(d,m,v){state.bpm=v}
function bar(t){
    var a=/^\s*(\d+)\s*\.\s*\d+\s*\.\s*\d+\s*\.\s*\d+\s*$/.exec(t||'')
    return a ? Number(a[1]) : null
}
function guard(d){
    if (!job) return
    var b=bar(state.position)
    var now=Date.now()
    if(state.recording){job=null;state.result='recording';return}
    if(state.playing) job.started=true
    if(job.started&&!state.playing){job=null;state.result='interrupted';return}
    var end=b!==null && b>=job.end
    if(end || b===null || b<job.begin || now-job.ping>4000 || now-job.at>125000){
        var running=state.playing
        job=null
        state.result=end?'boundary':'watchdog'
        if(running) pulse(stop,d)
    }
}
input.mOnSysex=function(d,bytes){
    if(bytes.length>512||bytes[0]!==240||bytes[1]!==125||bytes[bytes.length-1]!==247)return
    var s=''
    for(var i=2;i<bytes.length-1;i++)s+=String.fromCharCode(bytes[i])
    if(s.slice(0,4)!=='CN6:')return
    try{
        var q=JSON.parse(s.slice(4))
        if(!/^[a-f0-9]{10}$/.test(q.id)||q.id===last)return
        q.received=Date.now()
        pending=q
    }catch(e){}
}
function execute(d,m,q){
    if(q.op==='status') {
        if(job && q.ticket===job.ticket)job.ping=Date.now()
        return
    }
    if(state.recording!==false || typeof state.playing!=='boolean')throw 'Transport unavailable or recording'
    if(q.op==='stop'){
        job=null
        if(state.playing)pulse(stop,d)
        return
    }
    if(job)throw 'Pass active'
    if(q.op==='play'){if(!state.playing)pulse(start,d);return}
    if(q.op==='cycle'){
        if(typeof state.cycle!=='boolean'||typeof q.enabled!=='boolean')throw 'Cycle state unknown'
        if(state.cycle!==q.enabled)cycle.setProcessValue(d,q.enabled?1:0)
        return
    }
    if(state.playing||bar(state.position)===null)throw 'Stop and select Bars+Beats'
    if(q.op==='locate'){
        if(!/^\d{1,6}\.\d{1,3}\.\d{1,3}\.\d{1,4}$/.test(q.time))throw 'Invalid position'
        primary.mTransportLocator.setTime(m,q.time)
        return
    }
    if(q.op==='pass' && (q.bars===8||q.bars===16) && state.cycle===false){
        var b=bar(state.position)
        if(b!==q.begin || !/\.\s*0*1\s*\.\s*0*1\s*\.\s*0+\s*$/.test(state.position))throw 'Unexpected start'
        job={begin:b,end:b+q.bars,at:Date.now(),ping:Date.now(),ticket:q.id}
        state.result='running'
        pulse(start,d)
        return
    }
    throw 'Command unavailable'
}
page.mOnIdle=function(d,m){
    guard(d)
    if(!pending)return
    var q=pending
    pending=null
    last=q.id
    state.error=''
    try{
        if(Date.now()-q.received>800)throw 'Expired'
        execute(d,m,q)
    }catch(e){state.error=String(e)}
    state.id=q.id
    var reply='CN6:'+JSON.stringify(state)
    var data=[240,125]
    for(var i=0;i<reply.length;i++){var n=reply.charCodeAt(i);data.push(n<128?n:63)}
    data.push(247)
    output.sendMidi(d,data)
}
page.mOnDeactivate=function(d){
    var halt=job && state.playing && state.recording===false
    pending=null;job=null
    if(halt)pulse(stop,d)
    state={}
}
