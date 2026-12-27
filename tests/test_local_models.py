from filingproof.search.local_models import load_model


def test_a_saved_model_is_used_without_going_online():
    calls = []
    load_model(lambda name, **options: calls.append(options["local_files_only"]), "small-model")
    assert calls == [True]


def test_a_missing_model_is_downloaded():
    calls = []

    def load(name, **options):
        calls.append(options["local_files_only"])
        if options["local_files_only"]:
            raise OSError("not here")
        return name

    assert load_model(load, "small-model") == "small-model"
    assert calls == [True, False]
