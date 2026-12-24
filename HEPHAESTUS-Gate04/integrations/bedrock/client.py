"""One bounded Bedrock Converse call; model output is data, never a command."""
from core.errors import HephError

def heartbeat(client, model):
    response = client.converse(
        modelId=model,
        messages=[{"role":"user","content":[{"text":"HEPHAESTUS startup check. Reply with exactly: HEPHAESTUS ONLINE"}]}],
        inferenceConfig={"maxTokens":64},
    )
    parts = response.get("output",{}).get("message",{}).get("content",[])
    text = " ".join(x["text"] for x in parts if isinstance(x.get("text"),str)).strip()
    if not text:
        raise HephError("Bedrock returned no text; inspect approved model compatibility")
    usage = response.get("usage",{})
    return {"status":"ONLINE","expected_phrase":text.strip() == "HEPHAESTUS ONLINE",
            "input_tokens":usage.get("inputTokens"),"output_tokens":usage.get("outputTokens")}
