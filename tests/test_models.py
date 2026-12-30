import copy
import copyreg
import pickle
import unittest
from textwrap import dedent

from conllu import parse
from conllu.models import Metadata, SentenceGenerator, SentenceList, Token, TokenList, TokenTree
from conllu.parser import ParseException, serialize
from tests.helpers import capture_print


class TestToken(unittest.TestCase):
    def test_xupos_to_xupostag(self):
        token = Token({"id": 1, "xpos": "DT", "upos": "DET"})
        self.assertEqual(token["xpos"], "DT")
        self.assertEqual(token["xpostag"], "DT")
        self.assertEqual(token["upos"], "DET")
        self.assertEqual(token["upostag"], "DET")
        self.assertEqual(token.get("xpos"), "DT")
        self.assertEqual(token.get("xpostag"), "DT")
        self.assertEqual(token.get("upos"), "DET")
        self.assertEqual(token.get("upostag"), "DET")

    def test_xupostag_to_xupos(self):
        token = Token({"id": 1, "xpostag": "DT", "upostag": "DET"})
        self.assertEqual(token["xpos"], "DT")
        self.assertEqual(token["xpostag"], "DT")
        self.assertEqual(token["upos"], "DET")
        self.assertEqual(token["upostag"], "DET")
        self.assertEqual(token.get("xpos"), "DT")
        self.assertEqual(token.get("xpostag"), "DT")
        self.assertEqual(token.get("upos"), "DET")
        self.assertEqual(token.get("upostag"), "DET")

    def test_invalid_key_access(self):
        token = Token({"id": 1, "xpostag": "DT", "upostag": "DET"})
        with self.assertRaises(KeyError):
            token["inexistent_value"]

        self.assertEqual(token.get("inexistent_value"), None)
        self.assertEqual(token.get("inexistent_value", "HEJ"), "HEJ")

    def test_missing_upos_and_upostag(self):
        token = Token({"id": 1})
        self.assertEqual(token["upos"], None)
        self.assertEqual(token.get("upos"), None)

    def test_str(self):
        self.assertEqual(str(Token({"id": 1, "form": "The"})), "The")
        self.assertEqual(str(Token({"id": 1})), "id=1")
        self.assertEqual(str(Token({"x": 1})), "")

class TestTokenList(unittest.TestCase):
    def test_constructor(self):
        with self.assertRaises(ParseException):
            TokenList({"id": 1})

    def test_eq(self):
        self.assertEqual(
            TokenList([{"id": 1}]),
            TokenList([{"id": 1}])
        )
        self.assertNotEqual(
            TokenList([{"id": 1}], metadata={"meta": "data"}),
            TokenList([{"id": 1}])
        )
        self.assertEqual(
            TokenList([{"id": 1}], metadata={"meta": "data"}),
            TokenList([{"id": 1}], metadata={"meta": "data"})
        )
        self.assertEqual(
            TokenList([{"id": 1}]),
            [{"id": 1}]
        )

    def test_len(self):
        tokenlist = TokenList([{"id": 1}, {"id": 2}, {"id": 3}])
        self.assertEqual(3, len(tokenlist))

    def test_clear(self):
        tokenlist = TokenList([{"id": 1}, {"id": 2}, {"id": 3}], {"meta": "data"})
        tokenlist.clear()
        self.assertEqual(len(tokenlist), 0)
        self.assertEqual(tokenlist.metadata, Metadata())

    def test_copy(self):
        tokenlist1 = TokenList([{"id": 1}, {"id": 2}, {"id": 3}], {"meta": "data"})
        tokenlist2 = tokenlist1.copy()
        self.assertIsNot(tokenlist1, tokenlist2)
        self.assertEqual(tokenlist1, tokenlist2)

    def test_copy_does_not_share_metadata(self):
        tokenlist1 = TokenList([{"id": 1}], {"meta": "data"})
        tokenlist2 = tokenlist1.copy()
        tokenlist2.extend(TokenList([{"id": 2}], {"meta": "other"}))
        self.assertEqual(tokenlist1.metadata, {"meta": "data"})
        self.assertEqual(tokenlist2.metadata, {"meta": "other"})

    def test_copy_module_keeps_rows_with_fewer_columns(self):
        data = "# text = The dog\n1\tThe\tthe\tDET\n2\tdog\tdog\tNOUN\n\n"
        for copy_function in (copy.copy, copy.deepcopy):
            with self.subTest(copy_function=copy_function.__name__):
                tokenlist = parse(data)[0]
                copied = copy_function(tokenlist)
                self.assertIsNot(copied, tokenlist)
                self.assertEqual(copied.serialize(), data)
                self.assertEqual(tokenlist.serialize(), data)

    def test_copy_module_preserves_shared_references(self):
        sentence = parse("1\tThe")[0]
        sentence.extend([sentence[0]])
        sentence.metadata["token"] = sentence[0]
        sentence.parent = sentence

        shallow = copy.copy(sentence)
        self.assertIs(shallow[0], sentence[0])
        self.assertIs(shallow.metadata, sentence.metadata)
        self.assertIs(shallow.parent, sentence)

        deep = copy.deepcopy(sentence)
        self.assertIsNot(deep[0], sentence[0])
        self.assertIs(deep[0], deep[1])
        self.assertIs(deep[0], deep.metadata["token"])
        self.assertIs(deep.parent, deep)

    def test_copy_module_preserves_slots(self):
        class Annotated(TokenList):
            __slots__ = ("source",)

        sentence = Annotated()
        sentence.source = ["file"]
        self.assertIs(copy.copy(sentence).source, sentence.source)
        deep = copy.deepcopy(sentence)
        self.assertIsInstance(deep, Annotated)
        self.assertEqual(deep.source, sentence.source)
        self.assertIsNot(deep.source, sentence.source)

    def test_copy_module_respects_new_arguments(self):
        class Named(TokenList):
            def __new__(cls, tokens):
                return list.__new__(cls)

            def __getnewargs__(self):
                return ([],)

        sentence = Named([{"id": 1}])
        for copier in (copy.copy, copy.deepcopy):
            with self.subTest(copier=copier):
                copied = copier(sentence)
                self.assertIsInstance(copied, Named)
                self.assertEqual(copied, sentence)

    def test_copy_module_respects_state_hooks(self):
        class Cached(TokenList):
            def __getstate__(self):
                return {k: v for k, v in vars(self).items() if k != "cache"}

            def __setstate__(self, state):
                vars(self).update(state)
                self.cache = {}

        sentence = Cached([{"id": 1}], default_fields=["id", "form"])
        sentence.cache = {"old": True}
        for copier in (copy.copy, copy.deepcopy):
            with self.subTest(copier=copier):
                copied = copier(sentence)
                self.assertEqual(copied.cache, {})
                self.assertEqual(copied.default_fields, sentence.default_fields)
                self.assertEqual(copied.serialize(), "1\n\n")

    def test_copy_module_respects_custom_reductions(self):
        class Shared(TokenList):
            def __reduce__(self):
                return "shared"

        shared = Shared()
        self.assertIs(copy.copy(shared), shared)
        self.assertIs(copy.deepcopy(shared), shared)

        class Registered(TokenList):
            pass

        # The registered factory creates the row and the fifth reduction
        # element restores it by index, without a separate state dictionary.
        def reduce_sentence(sentence):
            return Registered, ([{}],), None, None, enumerate(sentence)

        copyreg.pickle(Registered, reduce_sentence)
        self.addCleanup(copyreg.dispatch_table.pop, Registered)
        sentence = Registered([{"id": 1}])
        self.assertIs(copy.copy(sentence)[0], sentence[0])
        deep = copy.deepcopy(sentence)
        self.assertEqual(deep, sentence)
        self.assertIsNot(deep[0], sentence[0])

    def test_deepcopy_shares_nothing(self):
        tokenlist1 = TokenList([{"id": 1, "feats": {"Case": "Nom"}}], {"meta": "data"}, ["id", "feats"])
        tokenlist1.source = ["file"]
        tokenlist2 = copy.deepcopy(tokenlist1)
        tokenlist2[0]["feats"]["Case"] = "Acc"
        tokenlist2.metadata["meta"] = "other"
        tokenlist2.source.append("other")
        self.assertEqual(tokenlist1, TokenList([{"id": 1, "feats": {"Case": "Nom"}}], {"meta": "data"}))
        self.assertEqual(tokenlist1.source, ["file"])
        self.assertEqual(tokenlist2.default_fields, ["id", "feats"])

    def test_extend_tokenlist_no_metadata_with_list(self):
        tokenlist1 = TokenList([{"id": 1}, {"id": 2}, {"id": 3}])
        tokenlist2 = [{"id": 4}, {"id": 5}, {"id": 6}]
        tokenlist1.extend(tokenlist2)
        tokenlist3 = TokenList([{"id": 1}, {"id": 2}, {"id": 3}, {"id": 4}, {"id": 5}, {"id": 6}])
        self.assertEqual(tokenlist1, tokenlist3)

    def test_extend_tokenlist_and_merge_metadata(self):
        tokenlist4 = TokenList([{"id": 1}, {"id": 2}, {"id": 3}], {"meta1": "data1"})
        tokenlist5 = TokenList([{"id": 4}, {"id": 5}, {"id": 6}], {"meta2": "data2"})
        tokenlist4.extend(tokenlist5)
        tokenlist6 = TokenList([{"id": 1}, {"id": 2}, {"id": 3}, {"id": 4}, {"id": 5}, {"id": 6}],
                               {"meta1": "data1", "meta2": "data2"})
        self.assertEqual(tokenlist4, tokenlist6)

    def test_extend_with_token_generator(self):
        sentence = TokenList([Token(id=1, form="one")], metadata={"sent_id": "a"})
        sentence.extend(Token(id=i, form=word) for i, word in enumerate(["two", "three"], 2))
        self.assertEqual(sentence.serialize(), "# sent_id = a\n1\tone\n2\ttwo\n3\tthree\n\n")

    def test_extend_with_dict_list(self):
        tokenlist = TokenList([{"id": 1}])
        tokenlist.extend([{"id": 2}, {"id": 3}])
        self.assertEqual(tokenlist, TokenList([{"id": 1}, {"id": 2}, {"id": 3}]))

    def test_empty(self):
        tokenlist = TokenList()
        self.assertEqual(tokenlist, TokenList([]))

    def test_append(self):
        tokenlist = TokenList()
        tokenlist.append(Token({"id": 1}))
        self.assertEqual(tokenlist, TokenList([{"id": 1}]))

        tokenlist.append({"id": 2})
        self.assertEqual(tokenlist, TokenList([{"id": 1}, {"id": 2}]))
        self.assertEqual(type(tokenlist[1]), Token)

    def test_append_preserves_columns_when_fields_are_omitted(self):
        sentence = parse("1\tGo\tgo\tVERB\t_\t_\t0\troot\t_\t_")[0]
        sentence.append({"id": 2, "form": "now", "head": 1, "deprel": "advmod"})

        self.assertEqual(sentence.serialize().splitlines()[1], "2\tnow\t_\t_\t_\t_\t1\tadvmod\t_\t_")

    def test_extend_preserves_internal_gaps_and_short_rows(self):
        sentence = parse("1\tGo")[0]
        sentence.extend([{"id": 2, "form": "now", "head": 1, "deprel": "advmod"}])
        self.assertEqual(sentence.serialize(), "1\tGo\n2\tnow\t_\t_\t_\t_\t1\tadvmod\n\n")

    def test_insert_preserves_custom_column_order(self):
        sentence = TokenList(default_fields=["id", "form", "tag"])
        token = Token({"tag": "VERB", "id": 1})
        sentence.insert(0, token)

        self.assertIs(sentence[0], token)
        self.assertEqual(sentence.serialize(), "1\t_\tVERB\n\n")

    def test_shared_token_uses_column_order_of_each_list(self):
        source = parse("1\tGo\tV", fields=["id", "form", "tag"])[0]
        target = TokenList(default_fields=["id", "tag", "form"])
        target.append(source[0])

        self.assertIs(target[0], source[0])
        self.assertEqual(source.serialize(), "1\tGo\tV\n\n")
        self.assertEqual(target.serialize(), "1\tV\tGo\n\n")

    def test_default_fields_iterator_survives_serialization(self):
        sentence = TokenList(default_fields=iter(["id", "form", "tag"]))
        sentence.serialize()
        sentence.append({"id": 1, "form": "Go"})
        self.assertEqual(sentence.serialize(), "1\tGo\t_\n\n")

        sentence.append({"id": 2, "tag": "ADV"})
        self.assertEqual(sentence.serialize(), "1\tGo\t_\n2\t_\tADV\n\n")

    def test_extend_preserves_legacy_pos_columns(self):
        sentence = parse("1\tGo\tgo\tVERB\tVB\t_\t0\troot\t_\t_")[0]
        fields = ["id", "form", "lemma", "upostag", "xpostag", "feats", "head", "deprel", "deps", "misc"]
        row = "2\tnow\tnow\tADV\tRB\t_\t1\tadvmod\t_\t_"
        legacy = parse(row, fields=fields)[0]
        sentence.extend(legacy)

        self.assertEqual(sentence.serialize().splitlines()[1], row)
        token = parse(sentence.serialize())[0][1]
        self.assertEqual((token["upos"], token["xpos"], token["head"], token["deprel"]), ("ADV", "RB", 1, "advmod"))

    def test_append_uses_pos_aliases_without_adding_placeholders(self):
        sentence = TokenList(default_fields=["id", "upostag", "xpostag"])
        token = Token({"xpos": "VB", "id": 1, "upos": "VERB"})
        sentence.append(token)

        self.assertEqual(sentence.serialize(), "1\tVERB\tVB\n\n")
        self.assertEqual(list(token), ["xpos", "id", "upos"])

    def test_explicit_pos_columns_are_distinct(self):
        sentence = TokenList(default_fields=["id", "upos", "xpos", "upostag", "xpostag"])
        sentence.append({"id": 1, "upostag": "old", "xpos": "new"})
        self.assertEqual(sentence.serialize(), "1\t_\tnew\told\t_\n\n")

    def test_insert(self):
        tokenlist = TokenList()
        tokenlist.insert(0, Token({"id": 1}))
        self.assertEqual(tokenlist, TokenList([{"id": 1}]))

        tokenlist.insert(1, {"id": 2})
        self.assertEqual(tokenlist, TokenList([{"id": 1}, {"id": 2}]))
        self.assertEqual(type(tokenlist[1]), Token)

    def test_remove(self):
        tokenlist = TokenList([{"id": 1}, {"id": 2}])
        tokenlist.remove(Token({"id": 1}))
        self.assertEqual(tokenlist, TokenList([{"id": 2}]))

        tokenlist.remove({"id": 2})
        self.assertEqual(tokenlist, TokenList())

    def test_index(self):
        tokenlist = TokenList([{"id": 1}, {"id": 2}])
        self.assertEqual(tokenlist.index(Token({"id": 1})), 0)
        self.assertEqual(tokenlist.index({"id": 2}), 1)

    def test_count(self):
        tokenlist = TokenList([{"id": 1}, {"id": 1}, {"id": 2}])
        self.assertEqual(tokenlist.count(Token({"id": 1})), 2)
        self.assertEqual(tokenlist.count({"id": 2}), 1)

    def test_setitem_write_token_to_index(self):
        tokenlist = TokenList([{"id": 1}, {"id": 2}])
        tokenlist[0] = Token({"id": 3})
        self.assertEqual(tokenlist, TokenList([{"id": 3}, {"id": 2}]))

    def test_setitem_write_dict_to_index(self):
        tokenlist = TokenList([{"id": 1}, {"id": 2}])
        tokenlist[1] = {"id": 3}
        self.assertEqual(tokenlist, TokenList([{"id": 1}, {"id": 3}]))
        self.assertEqual(type(tokenlist[1]), Token)

    def test_setitem_write_list_of_dicts_to_slice(self):
        tokenlist = TokenList([{"id": 1}, {"id": 2}])
        tokenlist[:] = [{"id": 1}]
        self.assertEqual(tokenlist, TokenList([{"id": 1}]))
        self.assertEqual(type(tokenlist[0]), Token)

    def test_getitem_read_from_slice(self):
        tokenlist = TokenList([{"id": 1}, {"id": 2}, {"id": 3}])
        self.assertEqual(tokenlist[0:2], [{"id": 1}, {"id": 2}])

    def test_setitem_write_to_token(self):
        tokenlist = TokenList([{"id": 1}, {"id": 2}])
        self.assertEqual(tokenlist[1]["id"], 2)
        tokenlist[1]["id"] = 3
        self.assertEqual(tokenlist[1]["id"], 3)

class TestParsingTrickyTrees(unittest.TestCase):
    def assertTreeEqual(self, tree, other):
        self.assertEqual(tree.token, other.token)
        self.assertEqual(len(tree.children), len(other.children))
        for i, child in enumerate(tree.children):
            self.assertTreeEqual(child, other.children[i])

    def test_simple_tree(self):
        tokenlist = TokenList([
            Token([("id", 2), ("form", "dog"), ("head", 0)]),
            Token([("id", 1), ("form", "a"), ("head", 2)]),
        ])
        tree = TokenTree(
            token=Token([("id", 2), ("form", "dog"), ("head", 0)]),
            children=[TokenTree(
                token=Token([("id", 1), ("form", "a"), ("head", 2)]),
                children=[]
            )]
        )
        self.assertTreeEqual(tokenlist.to_tree(), tree)

    def test_removes_negative_nodes(self):
        tokenlist = TokenList([
            Token([("id", 2), ("form", "dog"), ("head", 0)]),
            Token([("id", 1), ("form", "a"), ("head", 2)]),
            Token([("id", 3), ("form", "😍"), ("head", -1)]),
        ])
        tree = TokenTree(
            token=Token([("id", 2), ("form", "dog"), ("head", 0)]),
            children=[TokenTree(
                token=Token([("id", 1), ("form", "a"), ("head", 2)]),
                children=[]
            )]
        )
        self.assertTreeEqual(tokenlist.to_tree(), tree)

    def test_multiple_root_nodes(self):
        tokenlist = TokenList([
            Token([('id', 1), ('form', 'To'), ('head', 0)]),
            Token([('id', 2), ('form', 'appear'), ('head', 1)]),
            Token([('id', 4), ('form', 'EMNLP'), ('head', 0)]),
            Token([('id', 5), ('form', '2014'), ('head', 4)]),
            Token([('id', 6), ('form', 'Yay!'), ('head', 0)]),
        ])
        tree = TokenTree(
            token=Token([("id", 0), ("form", "_"), ("deprel", "root")]),
            children=[
                TokenTree(
                    token=Token([("id", 1), ("form", "To"), ("head", 0)]),
                    children=[TokenTree(
                        token=Token([("id", 2), ("form", "appear"), ("head", 1)]),
                        children=[]
                    )]
                ),
                TokenTree(
                    token=Token([("id", 4), ("form", "EMNLP"), ("head", 0)]),
                    children=[TokenTree(
                        token=Token([("id", 5), ("form", "2014"), ("head", 4)]),
                        children=[]
                    )]
                ),
                TokenTree(
                    token=Token([("id", 6), ("form", "Yay!"), ("head", 0)]),
                    children=[]
                ),
            ]
        )
        self.assertTreeEqual(tokenlist.to_tree(), tree)

    def test_no_root_nodes(self):
        tokenlist = TokenList([
            Token([('id', 1), ('form', 'To'), ('head', 1)]),
            Token([('id', 2), ('form', 'appear'), ('head', 2)]),
        ])
        with self.assertRaises(ParseException):
            tokenlist.to_tree()

    def test_explicit_root_row_is_excluded_from_the_tree(self):
        # Some tools emit an explicit artificial-root row with ID 0; a word
        # never has ID 0, and keeping the row made the tree walk recurse
        # into the root's children forever.
        tokenlist = TokenList([
            Token([('id', 0), ('form', '<ROOT>'), ('head', 0)]),
            Token([('id', 1), ('form', 'word'), ('head', 0)]),
        ])
        tree = TokenTree(
            token=Token([("id", 1), ("form", "word"), ("head", 0)]),
            children=[]
        )
        self.assertTreeEqual(tokenlist.to_tree(), tree)

    def test_only_root_row_raises_no_head_node(self):
        tokenlist = TokenList([
            Token([('id', 0), ('form', '<ROOT>'), ('head', 0)]),
        ])
        with self.assertRaises(ParseException):
            tokenlist.to_tree()

    def test_duplicate_id_self_ancestor_raises_clean_error(self):
        # Duplicate IDs can make a token its own ancestor: token 2 points at
        # head 2, so once the walk reaches it through its ID-2 sibling it
        # re-enters its own subtree forever.
        tokenlist = TokenList([
            Token([('id', 1), ('form', 'r'), ('head', 0)]),
            Token([('id', 2), ('form', 'a'), ('head', 1)]),
            Token([('id', 2), ('form', 'b'), ('head', 2)]),
        ])
        with self.assertRaisesRegex(ParseException, "Found cyclic dependency, can't build tree"):
            tokenlist.to_tree()

    def test_indirect_cycle_raises_clean_error(self):
        tokenlist = TokenList([
            Token([('id', 1), ('form', 'r'), ('head', 0)]),
            Token([('id', 2), ('form', 'a'), ('head', 1)]),
            Token([('id', 3), ('form', 'b'), ('head', 2)]),
            Token([('id', 2), ('form', 'c'), ('head', 3)]),
        ])
        with self.assertRaisesRegex(ParseException, "Found cyclic dependency, can't build tree"):
            tokenlist.to_tree()

    def test_duplicate_ids_without_a_cycle_still_build_a_tree(self):
        # Two siblings sharing an ID are malformed data, but they are not a
        # cycle: the guard must not mistake one for the other.
        tokenlist = TokenList([
            Token([('id', 1), ('form', 'r'), ('head', 0)]),
            Token([('id', 2), ('form', 'a'), ('head', 1)]),
            Token([('id', 2), ('form', 'b'), ('head', 1)]),
        ])
        tree = tokenlist.to_tree()
        self.assertEqual(len(tree.children), 2)


class TestSerialize(unittest.TestCase):

    def test_serialize_on_tokenlist(self):
        tokenlist = TokenList([{"id": 1}])
        self.assertEqual(tokenlist.serialize(), serialize(tokenlist))

    def test_pickling_tokenlist(self):
        tokenlist = TokenList([
            {"id": 1, "form": "a", "field": "x"},
            {"id": 2, "form": "dog", "field": "x"},
        ], metadata={"text": "a dog"})
        tokenlist_copy = pickle.loads(pickle.dumps(tokenlist))
        self.assertEqual(tokenlist, tokenlist_copy)

class TestFilter(unittest.TestCase):
    def test_basic_filtering(self):
        tokenlist = TokenList([
            {"id": 1, "form": "a", "field": "x"},
            {"id": 2, "form": "dog", "field": "x"},
        ])
        self.assertEqual(
            tokenlist.filter(id=0),
            TokenList([])
        )
        self.assertEqual(
            tokenlist.filter(id=1),
            TokenList([{"id": 1, "form": "a", "field": "x"}])
        )
        self.assertEqual(
            tokenlist.filter(),
            tokenlist
        )
        self.assertEqual(
            tokenlist.filter(field="x"),
            tokenlist
        )

    def test_metadata_propagates(self):
        tokenlist = TokenList([
            {"id": 1, "form": "a", "field": "x"},
            {"id": 2, "form": "dog", "field": "x"},
        ], metadata={"text": "a dog"})
        self.assertEqual(
            tokenlist.filter().metadata,
            tokenlist.metadata,
        )

    def test_filtering_does_not_change_the_original(self):
        tokenlist = TokenList(
            [{"id": 1, "form": "a"}, {"id": 2, "form": "dog"}],
            {"meta": "data"},
            default_fields=["id", "form", "lemma"],
        )
        filtered = tokenlist.filter(form="dog")
        filtered.metadata["meta"] = "other"
        self.assertEqual(filtered, TokenList([{"id": 2, "form": "dog"}], {"meta": "other"}))
        self.assertEqual(tokenlist, TokenList([{"id": 1, "form": "a"}, {"id": 2, "form": "dog"}], {"meta": "data"}))
        self.assertEqual(filtered.default_fields, ["id", "form", "lemma"])

    def test_and_filtering(self):
        tokenlist = TokenList([
            {"id": 1, "form": "a", "field": "x"},
            {"id": 2, "form": "dog", "field": "x"},
            {"id": 3, "form": "dog", "field": "y"},
        ])
        self.assertEqual(
            tokenlist.filter(field="x", id=2),
            TokenList([
                {"id": 2, "form": "dog", "field": "x"},
            ])
        )
        self.assertEqual(
            tokenlist.filter(field="x", id=3),
            TokenList([])
        )

    def test_deep_filtering(self):
        tokenlist = TokenList([
            {"form": "The", "feats": Token([('Definite', 'Def'), ('PronType', 'Art')])},
            {"form": "quick", "feats": Token([('Degree', 'Pos')])},
            {"form": "brown", "feats": Token([('Degree', 'Pos')])},
            {"form": "fox", "feats": Token([('Number', 'Sing')])},
        ])
        self.assertEqual(
            tokenlist.filter(feats__Degree="Pos"),
            TokenList([
                {"form": "quick", "feats": Token([('Degree', 'Pos')])},
                {"form": "brown", "feats": Token([('Degree', 'Pos')])},
            ])
        )
        self.assertEqual(
            tokenlist.filter(form="brown", feats__Degree="Pos"),
            TokenList([
                {"form": "brown", "feats": Token([('Degree', 'Pos')])},
            ])
        )
        self.assertEqual(
            tokenlist.filter(form="brown", feats__Degree="Pos", id=1),
            TokenList([])
        )
        self.assertEqual(
            tokenlist.filter(unknown__property__value="undefined"),
            TokenList([])
        )
        self.assertEqual(
            tokenlist.filter(unknown___property____value="undefined"),
            TokenList([])
        )

    def test_nested_filtering(self):
        tokenlist = TokenList([
            {"form": "The", "feats": Token([('Definite', 'Def'), ('PronType', 'Art')])},
            {"form": "quick", "feats": Token([('Degree', 'Pos')])},
            {"form": "brown", "feats": Token([('Degree', 'Pos')])},
            {"form": "fox", "feats": Token([('Number', 'Sing')])},
        ])
        self.assertEqual(
            tokenlist.filter(feats__Degree="Pos").filter(form="brown"),
            TokenList([
                {"form": "brown", "feats": Token([('Degree', 'Pos')])},
            ])
        )
        self.assertEqual(
            tokenlist.filter(form="brown").filter(feats__Degree="Pos"),
            TokenList([
                {"form": "brown", "feats": Token([('Degree', 'Pos')])},
            ])
        )
        self.assertEqual(
            tokenlist.filter(form="brown").filter(feats__Degree="Pos").filter(),
            TokenList([
                {"form": "brown", "feats": Token([('Degree', 'Pos')])},
            ])
        )
        self.assertEqual(
            tokenlist.filter(form="brown").filter(feats__Degree="Pos").filter(id=0),
            TokenList([])
        )

    def test_lambda_basic_filtering(self):
        tokenlist = TokenList([
            Token({'id': (1, '-', 2), 'form': "It's", 'lemma': '_', 'feats': None}),
            Token({'id': 1, 'form': 'It', 'lemma': 'it'}),
            Token({'id': 2, 'form': "'s", 'lemma': 'be'})
        ])

        self.assertEqual(
            tokenlist.filter(id=lambda x: type(x) is int),
            TokenList([
                Token({'id': 1, 'form': 'It', 'lemma': 'it'}),
                Token({'id': 2, 'form': "'s", 'lemma': 'be'})
            ])
        )
        self.assertEqual(
            tokenlist.filter(lemma=lambda x: x.startswith('b')),
            TokenList([
                Token({'id': 2, 'form': "'s", 'lemma': 'be'})
            ])
        )

    def test_lambda_deep_filtering(self):
        tokenlist = TokenList([
            Token({'id': (1, '-', 2), 'feats': None}),
            Token({'id': 1, 'feats': {'Case': 'Nom', 'Number': 'Sing'}}),
            Token({'id': 2, 'feats': {'Mood': 'Ind', 'Number': 'Sing'}})
        ])

        self.assertEqual(
            tokenlist.filter(feats__Mood=lambda x: x == 'Ind'),
            TokenList([
                Token({'id': 2, 'feats': {'Mood': 'Ind', 'Number': 'Sing'}})
            ])
        )

        self.assertEqual(
            tokenlist.filter(feats__Number=lambda x: x == 'Sing'),
            TokenList([
                Token({'id': 1, 'feats': {'Case': 'Nom', 'Number': 'Sing'}}),
                Token({'id': 2, 'feats': {'Mood': 'Ind', 'Number': 'Sing'}})
            ])
        )

    def test_mapping_field_filtering(self):
        tokenlist = TokenList([
            Token({'id': 1, 'form': 'The', 'feats': {'Definite': 'Def'}}),
            Token({'id': 2, 'form': 'dog', 'feats': None}),
        ])

        self.assertEqual(
            tokenlist.filter(feats=None),
            TokenList([Token({'id': 2, 'form': 'dog', 'feats': None})])
        )
        self.assertEqual(
            tokenlist.filter(feats={'Definite': 'Def'}),
            TokenList([Token({'id': 1, 'form': 'The', 'feats': {'Definite': 'Def'}})])
        )
        self.assertEqual(
            tokenlist.filter(feats=lambda x: x is not None and 'Definite' in x),
            TokenList([Token({'id': 1, 'form': 'The', 'feats': {'Definite': 'Def'}})])
        )
        self.assertEqual(
            tokenlist.filter(form__sub='x'),
            TokenList([])
        )


class TestTokenTree(unittest.TestCase):
    def test_repr_without_form_column(self):
        sentence = parse("1\t2\tdet\n2\t0\troot\n\n", fields=["id", "head", "deprel"])[0]
        tree = sentence.to_tree()

        self.assertEqual(repr(tree), "TokenTree<token={id=2}, children=[...]>")
        self.assertEqual(repr(tree.children[0]), "TokenTree<token={id=1}, children=None>")

    def test_repr_without_id_column(self):
        tree = TokenTree(token=Token(form="dog"), children=[])
        self.assertEqual(repr(tree), "TokenTree<token={form=dog}, children=None>")

    def test_eq(self):
        metadata = {"meta": "data"}

        tokentree1 = TokenTree(token={"id": 1}, children=[TokenTree(token={"id": 2}, children=[])])
        tokentree1.metadata = metadata

        tokentree2 = TokenTree(token={"id": 1}, children=[])
        self.assertNotEqual(tokentree1, tokentree2)

        # Not equal with a plain dict
        self.assertNotEqual(tokentree2, {"id": 1})

        tokentree2.metadata = metadata
        self.assertNotEqual(tokentree1, tokentree2)

        tokentree2.children = [TokenTree(token={"id": 2}, children=[])]
        self.assertEqual(tokentree1, tokentree1)
        self.assertEqual(tokentree1, tokentree2)

    def test_eq_handles_back_edges_without_skipping_other_children(self):
        left = TokenTree(Token(id=1), [])
        right = TokenTree(Token(id=1), [])
        left.children = [TokenTree(Token(id=2), []), left]
        right.children = [TokenTree(Token(id=2), []), right]
        self.assertEqual(left, right)
        right.children[0].token["id"] = 3
        self.assertNotEqual(left, right)

    def test_eq_preserves_child_order(self):
        first = TokenTree(token={"id": 1}, children=[])
        second = TokenTree(token={"id": 2}, children=[])
        left = TokenTree(token={"id": 3}, children=[first, second])
        right = TokenTree(token={"id": 3}, children=[second, first])
        self.assertNotEqual(left, right)

    def test_metadata(self):
        tree = TokenTree(token={"id": 1, "form": "hej"}, children=[])
        metadata = {"meta": "data"}
        tree.set_metadata(metadata)
        self.assertEqual(tree.metadata, metadata)

        tree = TokenTree(token={"id": 1, "form": "hej"}, children=[], metadata={"meta": "data"})
        self.assertEqual(tree.metadata, metadata)


class TestSerializeTree(unittest.TestCase):
    def test_tree_preserves_appended_token_columns(self):
        sentence = parse("1\tGo\t_\t_\t_\t_\t0\troot")[0]
        sentence.append({"id": 2, "form": "now", "head": 1, "deprel": "advmod"})

        tree = sentence.to_tree()
        self.assertEqual(tree.serialize(), sentence.serialize())
        self.assertEqual(parse(tree.serialize())[0][1]["head"], 1)

    def test_subtree_preserves_custom_columns(self):
        sentence = parse("1\tGo\t0", fields=["id", "form", "head"])[0]
        sentence.append({"head": 1, "id": 2, "form": "now"})

        child = sentence.to_tree().children[0]
        self.assertEqual(child.to_list().serialize(), "2\tnow\t1\n\n")

    def test_missing_child_id(self):
        child = TokenTree(token={"form": "a"}, children=[])
        tree = TokenTree(token={"id": 2, "form": "dog"}, children=[child])
        with self.assertRaisesRegex(ParseException, "missing 'id' field"):
            tree.serialize()

    def test_missing_id(self):
        tree = TokenTree(token={"form": "hej"}, children=[])
        with self.assertRaises(ParseException):
            tree.serialize()

    def test_flatten(self):
        tree = TokenTree(
            token=Token([("id", 2), ("form", "dog")]),
            children=[TokenTree(
                token=Token([("id", 1), ("form", "a")]),
                children=[]
            )]
        )
        self.assertEqual(
            tree.serialize(),
            dedent("""\
                1\ta
                2\tdog

            """)
        )
        tree = TokenTree(
            token=Token([("id", 1), ("form", "dog")]),
            children=[TokenTree(
                token=Token([("id", 2), ("form", "a")]),
                children=[]
            )]
        )
        self.assertEqual(
            tree.serialize(),
            dedent("""\
                1\tdog
                2\ta

            """)
        )

    def test_multiple_root_nodes(self):
        tokenlist = TokenList([
            Token([("id", 1), ("form", "Yes"), ("head", 0), ("deprel", "root")]),
            Token([("id", 2), ("form", "."), ("head", 0), ("deprel", "root")]),
        ])
        tree = tokenlist.to_tree()
        self.assertEqual(tree.to_list(), tokenlist)
        self.assertEqual(tree.serialize(), tokenlist.serialize())


class TestPrintTree(unittest.TestCase):
    def test_print_empty_list(self):
        tree = TokenTree(None, [])
        with self.assertRaises(ParseException):
            capture_print(tree.print_tree)

    def test_tree_without_deprel(self):
        tree = TokenTree(token={"id": 1, "form": "hej"}, children=[])
        with self.assertRaises(ParseException):
            capture_print(tree.print_tree)

    def test_tree_without_id(self):
        tree = TokenTree(token={"form": "hej", "deprel": "nmod"}, children=[])
        with self.assertRaises(ParseException):
            capture_print(tree.print_tree)

    def test_print_simple(self):
        tree = TokenTree(token={"id": "X", "deprel": "Y", "test": "data"}, children=[])
        result = capture_print(tree.print_tree)
        self.assertEqual(result, "(deprel:Y) test:data [X]\n")

    def test_print_with_children(self):
        tree = TokenTree(token={"id": "X", "deprel": "Y", "test": "data"}, children=[
            TokenTree(token={"id": "X", "deprel": "Y", "test": "data"}, children=[]),
            TokenTree(token={"id": "X", "deprel": "Y", "test": "data"}, children=[]),
        ])
        result = capture_print(tree.print_tree)

        self.assertEqual(result, dedent("""\
            (deprel:Y) test:data [X]
                (deprel:Y) test:data [X]
                (deprel:Y) test:data [X]
        """))


class TestSentenceList(unittest.TestCase):
    def test_init_empty_sentences_should_not_raise(self):
        SentenceList()

    def test_init_generator_sentences_should_not_raise(self):
        def test():
            yield

        SentenceList(test())

    def test_init_nonlist_raises(self):
        with self.assertRaises(ParseException):
            SentenceList((1, 2, 4))

    def test_extend_with_tuple(self):
        sentences = SentenceList(metadata={"source": "example"})
        sentence = TokenList([Token(id=1, form="one")])
        sentences.extend((sentence,))
        self.assertEqual(sentences, SentenceList([sentence], metadata={"source": "example"}))

    def test_extend_with_no_metadata(self):
        sl = SentenceList([TokenList([{"id": 1}])])
        del sl.metadata
        sl.extend(sl)
        self.assertTrue(hasattr(sl, "metadata"))
        self.assertIsNotNone(sl.metadata)

    def test_equals(self):
        tokenlists = [TokenList([{"id": 1}])]
        self.assertEqual(SentenceList(tokenlists), SentenceList(tokenlists))
        self.assertEqual(SentenceList(tokenlists), tokenlists)
        self.assertEqual(tokenlists, SentenceList(tokenlists))

        tokenlists2 = [TokenList([{"id": 2}])]
        self.assertNotEqual(SentenceList(tokenlists), SentenceList(tokenlists2))

    def test_clear(self):
        sentences = SentenceList([TokenList([{"id": 1}])], metadata={"a": 1})
        sentences.clear()
        self.assertEqual(sentences, SentenceList())

    def test_copy(self):
        sentences = SentenceList([TokenList([{"id": 1}])], metadata={"a": 1})
        sentences2 = sentences.copy()
        self.assertNotEqual(id(sentences), id(sentences2))
        self.assertEqual(sentences, sentences2)

    def test_copy_and_slice_do_not_share_metadata(self):
        sentences = SentenceList([TokenList([{"id": 1}])], metadata={"a": 1})
        for sentences2 in (sentences.copy(), sentences[:]):
            sentences2.extend(SentenceList([TokenList([{"id": 2}])], metadata={"a": 2}))
            self.assertEqual(sentences2.metadata, {"a": 2})
            self.assertEqual(sentences.metadata, {"a": 1})

    def test_extend(self):
        sentences = SentenceList([TokenList([{"id": 1}])], metadata={"a": 1})
        sentences2 = SentenceList([TokenList([{"id": 2}])], metadata={"b": 2})
        sentences3 = [TokenList([{"id": 3}])]

        sentences.extend(sentences2)
        self.assertEqual(
            sentences,
            SentenceList(
                [TokenList([{"id": 1}]), TokenList([{"id": 2}])], metadata={"a": 1, "b": 2}
            )
        )

        sentences.extend(sentences3)
        self.assertEqual(
            sentences,
            SentenceList(
                [
                    TokenList([{"id": 1}]), TokenList([{"id": 2}]), TokenList([{"id": 3}])
                ], metadata={"a": 1, "b": 2}
            )
        )

    def test_slicing_sentencelist_works_and_retains_metadata(self):
        sentences = SentenceList(
            [
                TokenList([{"id": 1}]),
                TokenList([{"id": 2}]),
                TokenList([{"id": 3}]),
            ],
            metadata={"a": 1}
        )
        self.assertEqual(sentences[1:2], SentenceList(
            [
                TokenList([{"id": 2}]),
            ],
            metadata={"a": 1}
        ))

    def test_slicing_with_single_int(self):
        sentences = SentenceList(
            [
                TokenList([{"id": 1}]),
                TokenList([{"id": 2}]),
                TokenList([{"id": 3}]),
            ],
            metadata={"a": 1}
        )
        self.assertEqual(sentences[1], TokenList([{"id": 2}]))

class TestSentenceGenerator(unittest.TestCase):
    def test_init_empty_sentences_should_not_raise(self):
        with self.assertRaises(TypeError):
            SentenceGenerator()

    def test_init_with_list_casts_to_iterator(self):
        sentences = SentenceGenerator([TokenList([{"id": 1}])])
        self.assertEqual(next(sentences), TokenList([{"id": 1}]))

    def test_init_raises_with_non_iterator(self):
        with self.assertRaises(ParseException):
            SentenceGenerator((1, 2, 4))

    def test_generator_generates(self):
        tokenlist1 = TokenList([{"id": 1}])
        tokenlist2 = TokenList([{"id": 2}])

        def two_sentences():
            yield tokenlist1
            yield tokenlist2

        self.assertEqual(list(SentenceGenerator(two_sentences())), [tokenlist1, tokenlist2])
        self.assertEqual(next(SentenceGenerator(two_sentences())), tokenlist1)


class TestDeepTrees(unittest.TestCase):
    def _deep_chain(self, count: int) -> TokenList:
        return TokenList([
            Token([("id", i), ("form", f"w{i}"), ("head", i - 1), ("deprel", "dep")])
            for i in range(1, count + 1)
        ])

    def test_to_tree_handles_deep_chains(self):
        # A long chain of heads recursed once per level before; 1200 tokens
        # blew past the default interpreter recursion limit (#156).
        tree = self._deep_chain(1200).to_tree()
        self.assertEqual(tree.token["id"], 1)
        flat = tree.to_list()
        self.assertEqual(len(flat), 1200)

    def test_equality_handles_deep_chains(self):
        left = self._deep_chain(1200).to_tree()
        right = self._deep_chain(1200).to_tree()
        self.assertEqual(left, right)

        leaf = right
        while leaf.children:
            leaf = leaf.children[0]
        leaf.set_metadata(Metadata(note="different"))
        self.assertNotEqual(left, right)

    def test_to_tree_handles_deep_chains_with_multiple_roots(self):
        tokenlist = self._deep_chain(1200)
        tokenlist.append(Token([("id", 1201), ("form", "r2"), ("head", 0), ("deprel", "root")]))
        tree = tokenlist.to_tree()
        # The fake root is the parent of both real roots.
        self.assertEqual(tree.token["id"], 0)
        # The fake root is not a word, so it is left out of the flattened list.
        self.assertEqual(len(tree.to_list()), 1201)

    def test_print_tree_handles_deep_chains(self):
        tree = self._deep_chain(1200).to_tree()
        result = capture_print(tree.print_tree)
        self.assertEqual(len(result.strip().split("\n")), 1200)
