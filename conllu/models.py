import copyreg
import typing as T
from collections import defaultdict
from collections.abc import Iterator, Mapping
from copy import deepcopy

from conllu.exceptions import ParseException
from conllu.serializer import serialize

DEFAULT_EXCLUDE_FIELDS = ('id', 'deprel', 'xpos', 'feats', 'head', 'deps', 'misc')

if T.TYPE_CHECKING:
    class SupportsIndex(T.Protocol):
        def __index__(self) -> int:
            pass

    class SupportsNext(T.Protocol):
        def __next__(self) -> int:
            pass

class Metadata(dict):
    pass

class Token(dict):
    MAPPING = {
        "upostag": "upos",
        "xpostag": "xpos",
        "upos": "upostag",
        "xpos": "xpostag",
    }

    def get(self, key: str, default: T.Optional[T.Any] = None) -> T.Any:
        if key not in self and key in self.MAPPING:
            key = self.MAPPING[key]

        return super(Token, self).get(key, default)

    def __missing__(self, key: str) -> T.Any:
        if key in self.MAPPING:
            return self.get(self.MAPPING[key])

        raise KeyError("'" + key + "'")

    def __str__(self) -> str:
        if 'form' in self:
            return self['form']

        if 'id' in self:
            return f"id={self['id']}"

        return ''

class TokenList(T.List[Token]):
    def __init__(
        self,
        tokens: T.Optional[T.Iterable[Token]] = None,
        metadata: T.Optional[Metadata] = None,
        default_fields: T.Optional[T.Iterable[str]] = None,
    ):
        tokens = tokens or []

        if not isinstance(tokens, list):
            raise ParseException("Can't create TokenList, tokens is not a list.")

        if len(tokens) > 0 and not isinstance(tokens[0], Token):
            tokens = [Token(token) for token in tokens]

        super(TokenList, self).__init__(tokens)

        self.metadata = metadata or Metadata()
        # Both token insertion and serialization need to iterate over the same fields.
        self.default_fields = tuple(default_fields) if isinstance(default_fields, Iterator) else default_fields

    def __repr__(self) -> str:
        tokens = ', '.join(str(token) for token in self)
        if not self.metadata:
            return f'TokenList<{tokens}>'
        else:
            metadata = ', '.join(f"{key}: \"{value}\"" for key, value in self.metadata.items())
            return f'TokenList<{tokens}, metadata={{{metadata}}}>'

    def __eq__(self, other: T.Any) -> bool:
        if not isinstance(other, TokenList):
            other = TokenList(other)

        return super(TokenList, self).__eq__(other) and self.metadata == other.metadata

    def __ne__(self, other: T.Any) -> bool:
        return not self == other

    def clear(self) -> None:
        super(TokenList, self).clear()
        self.metadata = Metadata()
        self.default_fields = None

    def copy(self) -> 'TokenList':
        tokens_copy = super().copy()
        return TokenList(tokens_copy, Metadata(self.metadata), self.default_fields)

    def __copy__(self) -> 'TokenList':
        return self._copy_tokens(None)

    def __deepcopy__(self, memo: T.Dict[int, T.Any]) -> 'TokenList':
        return self._copy_tokens(memo)

    def _copy_tokens(self, memo: T.Optional[T.Dict[int, T.Any]]) -> 'TokenList':
        # Use the same reconstruction protocol as copy, including subclass
        # construction and state hooks. Only row insertion needs to differ.
        reducer = copyreg.dispatch_table.get(type(self))
        reduction = reducer(self) if reducer is not None else self.__reduce_ex__(4)
        if isinstance(reduction, str):
            return self

        return self._rebuild_copy(memo, *reduction)

    def _rebuild_copy(
        self,
        memo: T.Optional[T.Dict[int, T.Any]],
        factory: T.Callable[..., T.Any],
        args: T.Tuple[T.Any, ...],
        state: T.Any = None,
        rows: T.Optional[T.Iterator[Token]] = None,
        pairs: T.Optional[T.Iterator[T.Tuple[T.Any, T.Any]]] = None,
    ) -> 'TokenList':
        def clone(value: T.Any) -> T.Any:
            return value if memo is None else deepcopy(value, memo)

        copied = factory(*(clone(arg) for arg in args))
        if memo is not None:
            memo[id(self)] = copied

        if state is not None:
            state = clone(state)
            if hasattr(copied, '__setstate__'):
                copied.__setstate__(state)
            else:
                attrs, slots = state if isinstance(state, tuple) and len(state) == 2 else (state, None)
                copied.__dict__.update(attrs or {})
                for name, value in (slots or {}).items():
                    setattr(copied, name, value)

        # append() would insert missing fields into short rows, including
        # the original tokens shared by a shallow copy.
        if rows is not None:
            list.extend(copied, rows if memo is None else (clone(row) for row in rows))
        if pairs is not None:
            for key, value in pairs:
                copied[clone(key)] = clone(value)
        return copied

    def extend(self, iterable: T.Union['TokenList', T.Iterable[Token]]) -> None:
        if not hasattr(self, "metadata"):
            self.metadata = Metadata()
        if not isinstance(iterable, TokenList):
            iterable = TokenList(iterable if isinstance(iterable, list) else list(iterable))
        super(TokenList, self).extend(iterable)
        self.metadata.update(iterable.metadata)

    def _field_keys(self, token: Token) -> T.Iterator[str]:
        fields = self.default_fields or ()
        for field in fields:
            alias = Token.MAPPING.get(field, field)
            # A schema that declares both spellings gives them separate columns.
            if field not in token and alias in token and alias not in fields:
                yield alias
            else:
                yield field

    def _dict_to_token_and_set_defaults(self, token: T.Union[dict, Token]) -> Token:
        if not isinstance(token, Token):
            token = Token(token)

        for field in self._field_keys(token):
            if field not in token:
                token[field] = "_"

        return token

    def append(self, token: T.Union[dict, Token]) -> None:
        token = self._dict_to_token_and_set_defaults(token)
        super(TokenList, self).append(token)

    def insert(self, i: 'SupportsIndex', token: T.Union[dict, Token]) -> None:
        token = self._dict_to_token_and_set_defaults(token)
        super(TokenList, self).insert(i, token)

    @T.overload
    def __setitem__(self, key: 'SupportsIndex', tokens: T.Union[dict, Token]) -> None: ...  # noqa, pragma: no cover

    @T.overload
    def __setitem__(self, key: slice, tokens: T.Union[T.Iterable[T.Union[dict, Token]], 'TokenList']) -> None: ...  # noqa, pragma: no cover

    def __setitem__(self, key, tokens):  # noqa: F811
        if isinstance(key, slice):
            tokens = [self._dict_to_token_and_set_defaults(token) for token in tokens]
            super(TokenList, self).__setitem__(key, tokens)
        else:
            token = tokens
            token = self._dict_to_token_and_set_defaults(token)
            super(TokenList, self).__setitem__(key, token)

    def serialize(self) -> str:
        return serialize(self)

    @staticmethod
    def head_to_token(sentence: 'TokenList') -> T.Dict[int, T.List[Token]]:
        if not sentence:
            raise ParseException("Can't parse tree, need a tokenlist as input.")

        if "head" not in sentence[0]:
            raise ParseException("Can't parse tree, missing 'head' field.")

        head_indexed = defaultdict(list)
        for token in sentence:
            # Filter out range and decimal ID:s before building tree
            if "id" in token and not isinstance(token["id"], int):
                continue

            # An ID of 0 is the artificial root of the tree, not a word
            # (CoNLL-U word IDs start at 1). Keeping such a token makes the
            # tree walk re-enter the root through its own children forever.
            if "id" in token and token["id"] == 0:
                continue

            # Filter out tokens with negative head, they are sometimes used to
            # specify tokens which should not be included in tree
            # Also filter out those that have no head, just exclude them from the tree.
            if (token.get("head") is None) or token["head"] < 0:
                continue

            head_indexed[token["head"]].append(token)

        if len(head_indexed[0]) == 0:
            raise ParseException("Found no head node, can't build tree")

        return head_indexed

    def to_tree(self) -> 'TokenTree':
        head_indexed = self.head_to_token(self)
        roots = head_indexed[0]
        if len(roots) == 1:
            token = roots[0]
        else:
            # Give multiple roots a single artificial parent.
            token = Token(id=0, form="_", deprel="root")

        root = TokenTree(token, [], self.metadata)
        root._default_fields = self.default_fields
        # Each iterator resumes at the next sibling when its child is done.
        # Only IDs on the current path form cycles. Siblings may share an ID.
        path = {token["id"]}
        stack = [(root, iter(head_indexed[token["id"]]))]
        while stack:
            parent, children = stack[-1]
            child = next(children, None)
            if child is None:
                path.remove(parent.token["id"])
                stack.pop()
                continue

            child_id = child["id"]
            if child_id in path:
                raise ParseException("Found cyclic dependency, can't build tree")
            node = TokenTree(child, [])
            node._default_fields = self.default_fields
            parent.children.append(node)
            path.add(child_id)
            stack.append((node, iter(head_indexed[child_id])))

        return root

    def filter(self, **kwargs: T.Any) -> 'TokenList':
        tokens = list(self)

        for query, value in kwargs.items():
            filtered_tokens = []
            for token in tokens:
                field = traverse_dict(token, query)
                if (callable(value) and value(field) is True) or field == value:
                    filtered_tokens.append(token)

            tokens = filtered_tokens

        return TokenList(tokens, Metadata(self.metadata), self.default_fields)


def traverse_dict(obj: T.Mapping[str, T.Any], query: str) -> T.Any:
    """Follow a __-separated path, returning None for missing keys or non-mapping parents."""
    current: T.Any = obj
    for name in query.split("__"):
        if not isinstance(current, Mapping):
            return None
        current = current.get(name)
    return current


class TokenTree(object):
    token: Token
    children: T.List['TokenTree']
    metadata: T.Optional[Metadata]
    # A subtree can be serialized on its own, using the original column order.
    _default_fields: T.Optional[T.Iterable[str]] = None

    def __init__(self, token: Token, children: T.List['TokenTree'], metadata: T.Optional[Metadata] = None):
        self.token = token
        self.children = children
        self.metadata = metadata

    def set_metadata(self, metadata: T.Optional[Metadata]) -> None:
        self.metadata = metadata

    def __repr__(self) -> str:
        # Custom column sets may leave out id or form, so only show what exists.
        shown = ', '.join(f'{key}={self.token[key]}' for key in ('id', 'form') if key in self.token)
        return 'TokenTree<' + \
            'token={' + shown + '}, ' + \
            'children=' + ('[...]' if self.children else 'None') + \
            '>'

    def __eq__(self, other: T.Any) -> bool:
        if not isinstance(other, TokenTree):
            return False

        # Comparing the child lists directly recurses once per tree level.
        stack: T.List[T.Tuple[TokenTree, TokenTree]] = [(self, other)]
        # Manually assembled trees can share children or contain back edges.
        compared: T.Set[T.Tuple[int, int]] = set()
        while stack:
            left, right = stack.pop()
            if left is right:
                continue
            if left.token != right.token or left.metadata != right.metadata:
                return False
            if len(left.children) != len(right.children):
                return False
            pair = (id(left), id(right))
            if left.children and pair not in compared:
                compared.add(pair)
                stack.extend(zip(left.children, right.children))
        return True

    def to_list(self):
        tokens = []
        for node, _ in self._walk():
            if not node.token or "id" not in node.token:
                raise ParseException("Could not flatten tree; missing 'id' field.")
            # Leave out the fake root that to_tree() adds above multiple root nodes
            if node.token["id"] != 0:
                tokens.append(node.token)

        return TokenList(sorted(tokens, key=lambda t: t['id']), self.metadata, self._default_fields)

    def serialize(self) -> str:
        return serialize(self.to_list())

    def print_tree(self, depth: int = 0, indent: int = 4,
                   exclude_fields: T.Sequence[str] = DEFAULT_EXCLUDE_FIELDS) -> None:
        for node, node_depth in self._walk(depth):
            if not node.token:
                raise ParseException("Can't print, token is None.")

            if "deprel" not in node.token or "id" not in node.token:
                raise ParseException("Can't print, token is missing either the id or deprel fields.")

            relevant_data = node.token.copy()
            for key in exclude_fields:
                if key in relevant_data:
                    del relevant_data[key]

            node_repr = ' '.join([
                '{key}:{value}'.format(key=key, value=value)
                for key, value in relevant_data.items()
            ])

            print(' ' * indent * node_depth + '(deprel:{deprel}) {node_repr} [{idx}]'.format(
                deprel=node.token['deprel'],
                node_repr=node_repr,
                idx=node.token['id'],
            ))

    def _walk(self, depth: int = 0) -> T.Iterator[T.Tuple['TokenTree', int]]:
        stack: T.List[T.Tuple[TokenTree, int]] = [(self, depth)]
        while stack:
            node, node_depth = stack.pop()
            yield node, node_depth
            stack.extend((child, node_depth + 1) for child in reversed(node.children))

class SentenceList(T.List[TokenList]):
    def __init__(
        self,
        sentences: T.Optional[T.Iterable[TokenList]] = None,
        metadata: T.Optional[Metadata] = None,
    ):
        sentences = sentences or []

        if hasattr(sentences, "__next__"):
            sentences = list(sentences)

        if not isinstance(sentences, list):
            raise ParseException("Can't create SentenceList, sentences is not a list.")

        super(SentenceList, self).__init__(sentences)

        self.metadata = metadata or Metadata()

    def __repr__(self) -> str:
        sentences = ', '.join(str(sentence) for sentence in self)
        if not self.metadata:
            return f'[{sentences}]'
        else:
            metadata = ', '.join(f"{key}: \"{value}\"" for key, value in self.metadata.items())
            return f'SentenceList<{sentences}, metadata={{{metadata}}}>'

    def __eq__(self, other: T.Any) -> bool:
        if not isinstance(other, SentenceList):
            other = SentenceList(other)

        return super(SentenceList, self).__eq__(other) and self.metadata == other.metadata

    def __ne__(self, other: T.Any) -> bool:
        return not self == other

    @T.overload
    def __getitem__(self, key: 'SupportsIndex') -> TokenList: ...  # noqa, pragma: no cover

    @T.overload
    def __getitem__(self, key: slice) -> "SentenceList": ...  # noqa, pragma: no cover

    def __getitem__(self, key):  # noqa: F811
        if isinstance(key, slice):
            return SentenceList(
                sentences=super(SentenceList, self).__getitem__(key),
                metadata=Metadata(self.metadata)
            )
        else:
            return super(SentenceList, self).__getitem__(key)

    def clear(self) -> None:
        super(SentenceList, self).clear()
        self.metadata = Metadata()

    def copy(self) -> 'SentenceList':
        sentences_copy = super().copy()
        return SentenceList(sentences_copy, Metadata(self.metadata))

    def extend(self, iterable: T.Union['SentenceList', T.Iterable[TokenList]]) -> None:
        if not hasattr(self, "metadata"):
            self.metadata = Metadata()
        if not isinstance(iterable, SentenceList):
            iterable = SentenceList(iterable if isinstance(iterable, list) else list(iterable))

        super(SentenceList, self).extend(iterable)

        self.metadata.update(iterable.metadata)


class SentenceGenerator(T.Iterable[TokenList]):
    def __init__(
        self,
        sentences: T.Iterator[TokenList],
        metadata: T.Optional[Metadata] = None,
    ):
        if isinstance(sentences, T.List):
            sentences = iter(sentences)

        if not isinstance(sentences, T.Iterator):
            raise ParseException("Can't create SentenceGenerator, sentences is not an iterator.")

        self.sentences = sentences
        self.metadata = metadata or Metadata()

    def __iter__(self) -> T.Iterator[TokenList]:
        return self.sentences.__iter__()

    def __next__(self) -> TokenList:
        return self.sentences.__next__()

    def __repr__(self) -> str:
        if not self.metadata:
            return f'SentenceGenerator<{id(self)}>'
        else:
            metadata = ', '.join(f"{key}: \"{value}\"" for key, value in self.metadata.items())
            return f'SentenceGenerator<{id(self)}, metadata={{{metadata}}}>'
