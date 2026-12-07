"""The harness of the roles for GigaChat: the request as the service takes it, the reply as a role reads it.

The service refuses (422) a call without a result and an empty result; after a message of the model with two calls its
next reply is 40,000 tokens with neither text nor calls; with an array parameter in a tool's schema it writes the
argument without an end (18 replies of 18 cut by length, none of 6 with the same parameter declared as a string)."""
import copy
import json

NO_RESULT, EMPTY = "(no result)", "(empty)"
ONLY_OF_ARRAYS = ("items", "minItems", "maxItems")


class Request:
    def __init__(self, body):
        tools, self.array_parameters = arrays_declared_as_strings(body.get("tools") or [])
        messages = calls_as_the_model_wrote_them(one_call_per_message(body["messages"]), self.array_parameters)
        self.body = {**body, "messages": messages, **({"tools": tools} if tools else {})}

    def reply(self, response):
        for choice in response.get("choices") or []:
            message = choice.get("message") or {}
            if message.get("tool_calls"):
                message["tool_calls"] = [with_array_arguments(call, self.array_parameters, as_array)
                                         for call in message["tool_calls"]]
        return response


def one_call_per_message(messages):
    taken, at = [], 0
    while at < len(messages):
        message = messages[at]
        at += 1
        if message["role"] == "tool":
            taken.append(message if message["content"] else {**message, "content": EMPTY})
            continue
        calls = message.get("tool_calls")
        if not calls:
            taken.append(message)
            continue
        result_of = {}
        while at < len(messages) and messages[at]["role"] == "tool":
            result_of.setdefault(messages[at]["tool_call_id"], messages[at])
            at += 1
        for position, call in enumerate(calls):
            text_goes_with_the_first_call = message.get("content") if position == 0 else ""
            taken.append({**message, "content": text_goes_with_the_first_call, "tool_calls": [call]})
            result = result_of.get(call["id"])
            if result is None:
                result = {"role": "tool", "tool_call_id": call["id"], "content": NO_RESULT}
            elif not result["content"]:
                result = {**result, "content": EMPTY}
            taken.append(result)
    return taken


def arrays_declared_as_strings(tools):
    declared, array_parameters = [], {}
    for tool in tools:
        properties = tool["function"]["parameters"]["properties"]
        arrays = [name for name, schema in properties.items() if schema.get("type") == "array"]
        if arrays:
            tool = copy.deepcopy(tool)
            for name in arrays:
                schema = tool["function"]["parameters"]["properties"][name]
                for keyword in ONLY_OF_ARRAYS:
                    schema.pop(keyword, None)
                schema["type"] = "string"
            array_parameters[tool["function"]["name"]] = arrays
        declared.append(tool)
    return declared, array_parameters


def calls_as_the_model_wrote_them(messages, array_parameters):
    return [{**message, "tool_calls": [with_array_arguments(call, array_parameters, as_string)
                                       for call in message["tool_calls"]]}
            if message.get("tool_calls") else message for message in messages]


def with_array_arguments(call, array_parameters, convert):
    function = call.get("function") or {}
    arrays = array_parameters.get(function.get("name")) or []
    try:
        arguments = json.loads(function.get("arguments") or "")
    except ValueError:
        return call
    if not isinstance(arguments, dict) or not any(name in arguments for name in arrays):
        return call
    arguments = {name: convert(value) if name in arrays else value for name, value in arguments.items()}
    return {**call, "function": {**function, "arguments": json.dumps(arguments, ensure_ascii=False)}}


def as_string(value):
    return json.dumps(value, ensure_ascii=False) if isinstance(value, list) else value


def as_array(value):    # "[14]" -> [14]; "14" -> [14]; "14, 15" -> [14, 15]; anything else stays for the tool to refuse
    if not isinstance(value, str):
        return value
    try:
        parsed = json.loads(value)
    except ValueError:
        parts = [part.strip() for part in value.split(",")]
        return [int(part) for part in parts] if parts and all(part.lstrip("-").isdigit() for part in parts) else value
    if isinstance(parsed, list):
        return parsed
    return [parsed] if isinstance(parsed, (int, str)) and not isinstance(parsed, bool) else value
