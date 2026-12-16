# Copyright (c) 2026 Khalid Salman. SPDX-License-Identifier: Apache-2.0
"""Optional authenticated text-only FastAPI facade. No API server on import."""
import hmac
import json
import os
import time
from collections import deque
from .core import Config,ValidationError,AlFarouqError,require,__version__

SAFE_TASKS=frozenset({'text.analyze','arabic.process','nlp.similarity','privacy.redact','text.language'})

class RateLimiter:
    """In-process sliding-window limiter per client address. Not a distributed or production-grade control."""
    def __init__(self,per_minute,*,clock=time.monotonic):
        self.per_minute=per_minute;self.clock=clock;self.hits={}
    def allow(self,key):
        if not self.per_minute:return True
        now=self.clock();q=self.hits.setdefault(key,deque())
        while q and now-q[0]>=60:q.popleft()
        if len(self.hits)>10000:
            for k in [k for k,v in self.hits.items() if not v or now-v[-1]>=60]:self.hits.pop(k,None)
        if len(q)>=self.per_minute:return False
        q.append(now);return True

def create_app(*,client=None,token=None,rate_limit_per_minute=120):
    fastapi=require('fastapi','api')
    from fastapi import FastAPI,Request,HTTPException
    from fastapi.concurrency import run_in_threadpool
    from .client import Client
    if type(rate_limit_per_minute)is not int or rate_limit_per_minute<0:raise ValidationError('rate_limit_per_minute must be a non-negative integer (0 disables)')
    client=client or Client();limiter=RateLimiter(rate_limit_per_minute)
    token=token if token is not None else os.environ.get('ALFAROUQ_API_KEY')
    if not isinstance(token,str) or len(token)<16:raise ValidationError('Set ALFAROUQ_API_KEY to a secret >=16 characters or pass a secret token. Do not put it in source control.')
    app=FastAPI(title='AlFarouq AI',version=__version__,description='Authenticated local text services; not a clinical/financial decision system.')
    @app.get('/health')
    def health():return {'status':'ok','version':__version__}
    def guard(request):
        address=request.client.host if request.client else 'unknown'
        if not limiter.allow(address):raise HTTPException(429,'Rate limit exceeded',headers={'Retry-After':'60'})
        supplied=request.headers.get('Authorization','')
        if not hmac.compare_digest(supplied.encode('utf-8','replace'),('Bearer '+token).encode()):raise HTTPException(401,'Valid bearer token required')
    @app.get('/v1/capabilities')
    def capabilities(request:Request):
        guard(request)
        return {'tasks':[c for c in client.capabilities() if c['name'] in SAFE_TASKS]}
    @app.post('/v1/run')
    async def run(request:Request):
        guard(request)
        size=0;chunks=[];budget=min(client.config.max_input_bytes,2_000_000)
        async for chunk in request.stream():
            size+=len(chunk)
            if size>budget:raise HTTPException(413,'Request too large')
            chunks.append(chunk)
        try:payload=json.loads(b''.join(chunks))
        except (ValueError,UnicodeError):raise HTTPException(422,'Body must be JSON')
        if not isinstance(payload,dict) or not isinstance(payload.get('inputs'),dict) or payload.get('task') not in SAFE_TASKS:raise HTTPException(403,'Only explicitly allowlisted text tasks are exposed')
        try:result=await run_in_threadpool(client.run,payload['task'],**payload['inputs'])
        except AlFarouqError as exc:raise HTTPException(422,str(exc))
        return result.to_dict()
    return app


def schema(*,config):
    from .core import Result
    # Schema inspection uses a documented test-only token and never starts a server.
    return Result('api.schema',{'openapi':create_app(token='schema-inspection-only').openapi()},'fastapi.openapi',['TestClient/schema validation is not public deployment, TLS, rate limiting or a production security audit.'])
