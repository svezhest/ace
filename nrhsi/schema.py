"""What is wrong with a value by its JSON Schema, in the words of the validator of the schema."""
import jsonschema

VALUE_SHOWN = 60


def is_integer(checker, value):
    return isinstance(value, int) and not isinstance(value, bool)


Validator = jsonschema.validators.extend(
    jsonschema.Draft202012Validator,
    type_checker=jsonschema.Draft202012Validator.TYPE_CHECKER.redefine("integer", is_integer))


def problems(value, schema):
    """-> a line for each thing wrong, the place in the value first: "runs[0].steps: [] should be non-empty".
    A value of the wrong type is named for its type only."""
    errors = sorted(Validator(schema).iter_errors(value), key=lambda error: list(error.absolute_path))
    of_wrong_type = {tuple(error.absolute_path) for error in errors if error.validator == "type"}
    return [place(error) + message(error) for error in errors
            if error.validator == "type" or tuple(error.absolute_path) not in of_wrong_type]


def place(error):
    return f"{error.json_path[2:]}: " if error.absolute_path else ""


def message(error):
    """The validator's message; a long value it starts with is cut."""
    value = repr(error.instance)
    if len(value) > VALUE_SHOWN and error.message.startswith(value):
        return value[:VALUE_SHOWN] + "…" + error.message[len(value):]
    return error.message
