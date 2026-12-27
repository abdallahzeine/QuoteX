def with_current_values(form_class, instance, sent):
    """Data for an update: the fields that were sent, over the stored ones.

    A ModelForm blanks every field missing from its data. Files are left out:
    it keeps those by itself.
    """
    data = {
        name: getattr(instance, name)
        for name, field in form_class.base_fields.items()
        if not field.widget.needs_multipart_form
    }
    for key in sent:
        data[key] = sent[key]
    return data
