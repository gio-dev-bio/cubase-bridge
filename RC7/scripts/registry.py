import inspect,typing
class Registry:
    def __init__(self):
        self.tools={}
    def tool(self):
        def add(f):
            self.tools[f.__name__]=f
            return f
        return add
server=Registry()

def schema(t):
    origin=typing.get_origin(t)
    args=typing.get_args(t)
    if origin is typing.Literal: return dict(type='string',enum=list(args))
    if origin is list: return dict(type='array',items=schema(args[0]))
    return dict(type={int:'integer',float:'number',bool:'boolean',str:'string',dict:'object'}[t])

def spec(f):
    props={}
    required=[]
    for k,p in inspect.signature(f).parameters.items():
        item=props[k]=schema(p.annotation)
        if p.default is inspect.Parameter.empty: required.append(k)
        else: item['default']=p.default
    return dict(name=f.__name__,description=inspect.getdoc(f),inputSchema=dict(type='object',properties=props,required=required,additionalProperties=False))

def check(v,s):
    t=s['type']
    if type(v) not in {'integer':[int],'number':[int,float],'string':[str],'boolean':[bool],'object':[dict],'array':[list]}[t]:
        raise ValueError('Tipo non valido: '+t)
    if type(v) is float and not __import__('math').isfinite(v): raise ValueError('Numero non finito')
    if 'enum' in s and v not in s['enum']: raise ValueError('Valore non ammesso')
    if t=='array':
        for item in v: check(item,s['items'])
