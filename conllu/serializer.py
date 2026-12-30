import typing as T

from conllu.exceptions import ParseException

if T.TYPE_CHECKING:
    from conllu.models import TokenList


SERIALIZABLE_TERMINAL_VALUE_TYPES = (int, float, bool, str)


def serialize_field(field: T.Any) -> str:
    if field is None:
        return '_'

    if isinstance(field, dict):
        if field == {}:
            return '_'

        fields = []
        for key, value in field.items():
            if value is None:
                value = "_"
            if value == "":
                fields.append(key)
                continue
            if isinstance(value, SERIALIZABLE_TERMINAL_VALUE_TYPES):
                fields.append(f'{key}={value}')
                continue
            else:
                value_type = type(value)
                raise TypeError(f"Received non-serializable field value of type {value_type}:\n{value}")

        return '|'.join(fields)

    if isinstance(field, tuple):
        return "".join([serialize_field(item) for item in field])

    if isinstance(field, list):
        if not field:
            return '_'

        pairs = []
        for pair in field:
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise ParseException("Can't serialize '{}', invalid format".format(field))
            key, value = pair
            pairs.append(serialize_field(value) + ":" + str(key))
        return "|".join(pairs)

    return "{}".format(field)

def serialize(tokenlist: 'TokenList') -> str:
    lines = []

    if tokenlist.metadata:
        for key, value in tokenlist.metadata.items():
            # Zero is a value too, like a sent_id that was set by counting from 0.
            if value or value == 0:
                line = f"# {key} = {value}"
            else:
                line = f"# {key}"
            lines.append(line)

    fields = tuple(tokenlist.default_fields or ())
    for token_data in tokenlist:
        values = token_data.values()
        if fields and tuple(token_data) != fields:
            # Fill gaps before populated columns, but preserve short rows.
            keys = list(tokenlist._field_keys(token_data))
            while keys and keys[-1] not in token_data:
                keys.pop()
            ordered = {key: token_data[key] if key in token_data else "_" for key in keys}
            ordered.update(token_data)
            values = ordered.values()
        line = '\t'.join(serialize_field(val) for val in values)
        lines.append(line)

    return '\n'.join(lines) + "\n\n"
