"""Text-only Converse interface; no model tools, retries, fallback or execution."""
import json
from botocore.config import Config
from botocore.exceptions import ClientError, BotoCoreError
from core.identity import assert_region
from core.reasoning_input import ReasoningRejected
from core.contract_io import parse_contract,ContractRejected
from schemas.reasoning import IntentDecision,ArchitectureChoice

MAX_PROMPT_BYTES=16384
MAX_RESPONSE_BYTES=8192
CAPS={"intent":(IntentDecision,384),"architecture":(ArchitectureChoice,256)}

def open_bedrock(runtime, settings):
    client=runtime.client("bedrock-runtime",region_name=settings.region,
        config=Config(connect_timeout=3,read_timeout=35,
            retries={"total_max_attempts":1,"mode":"standard"},
            use_fips_endpoint=False,use_dualstack_endpoint=False))
    assert_region(client.meta.region_name,settings.region)
    if client.meta.endpoint_url!=f"https://bedrock-runtime.{settings.region}.amazonaws.com":
        raise ReasoningRejected("UNEXPECTED_BEDROCK_ENDPOINT")
    return client

def error_code(exc):
    if isinstance(exc,ClientError):
        c=exc.response.get("Error",{}).get("Code")
        if c in {"AccessDeniedException","AccessDenied","UnauthorizedOperation"}:return "MODEL_ACCESS_DENIED"
        if c in {"ThrottlingException","TooManyRequestsException","Throttling","ServiceQuotaExceededException"}:return "MODEL_THROTTLED"
    return "MODEL_UNAVAILABLE"

class BudgetedReasoner:
    """One invocation per stage, one ordered pair per manual request."""
    def __init__(self,client,model):
        self.client=client
        self.model=model
        self.attempts=[]
        self.usage={}

    def call(self,stage,system,payload):
        if stage not in CAPS or stage in self.attempts or len(self.attempts)>=2:
            raise ReasoningRejected("INFERENCE_BUDGET_EXHAUSTED")
        if stage=="architecture" and self.attempts!=["intent"]:
            raise ReasoningRejected("INVALID_REASONING_ORDER")
        model,cap=CAPS[stage]
        user=json.dumps(payload,ensure_ascii=True,separators=(",",":"),allow_nan=False)
        if len(system.encode())+len(user.encode())>MAX_PROMPT_BYTES:
            raise ReasoningRejected("PROMPT_LIMIT")
        self.attempts.append(stage)
        try:
            r=self.client.converse(modelId=self.model,
                system=[{"text":system}],
                messages=[{"role":"user","content":[{"text":user}]}],
                inferenceConfig={"maxTokens":cap})
        except (ClientError,BotoCoreError,TimeoutError) as exc:
            raise ReasoningRejected(error_code(exc)) from None
        if not isinstance(r,dict):raise ReasoningRejected("MODEL_RESPONSE_INVALID")
        usage=r.get("usage")
        if not isinstance(usage,dict):raise ReasoningRejected("MODEL_USAGE_INVALID")
        a,b=usage.get("inputTokens"),usage.get("outputTokens")
        if type(a) is not int or type(b) is not int or a<0 or not 0<b<=cap:
            raise ReasoningRejected("MODEL_USAGE_INVALID")
        self.usage[stage]={"input_tokens":a,"output_tokens":b}
        if r.get("stopReason")!="end_turn":
            # Includes truncation, refusal/guardrail intervention, tool use etc.
            raise ReasoningRejected("MODEL_STOP_NOT_END_TURN")
        output=r.get("output")
        message=output.get("message") if isinstance(output,dict) else None
        parts=message.get("content") if isinstance(message,dict) and message.get("role")=="assistant" else None
        if not isinstance(parts,list) or len(parts)!=1 or not isinstance(parts[0],dict) or set(parts[0])!={"text"}:
            raise ReasoningRejected("MODEL_CONTENT_INVALID")
        text=parts[0]["text"]
        if not isinstance(text,str):raise ReasoningRejected("MODEL_CONTENT_INVALID")
        try:raw=text.encode("utf-8")
        except UnicodeError:raise ReasoningRejected("MODEL_CONTENT_INVALID") from None
        if not 0<len(raw)<=MAX_RESPONSE_BYTES:raise ReasoningRejected("MODEL_RESPONSE_LIMIT")
        try:return parse_contract(model,raw)
        except ContractRejected:raise ReasoningRejected("MODEL_CONTRACT_INVALID") from None

    def summary(self):
        return {"attempted_calls":len(self.attempts),
                "input_tokens_reported":sum(v["input_tokens"] for v in self.usage.values()),
                "output_tokens_reported":sum(v["output_tokens"] for v in self.usage.values()),
                "usage_complete":len(self.usage)==len(self.attempts),
                "output_token_budget":640}
