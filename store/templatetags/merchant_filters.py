from django import template

register = template.Library()


@register.inclusion_tag("admin/merchant_filters.html")
def merchant_filters(cl):
    quick = []
    fields = []
    active = []
    for spec in cl.filter_specs:
        key = getattr(spec, "parameter_name", None) or spec.field_path
        choices = list(spec.choices(cl))
        if not choices:
            continue
        if key == "status":
            quick = [choices[0]]
            for (value, label), option in zip(spec.field.flatchoices, choices[1:]):
                if value in ("preparing", "shipped"):
                    if option["selected"]:
                        active.append({"title": spec.title, "value": label, "remove": choices[0]["query_string"]})
                    continue
                option["display"] = label
                quick.append(option)
            continue
        if key == "stock":
            quick = choices
            continue
        title = spec.title
        selected = next((item for item in choices[1:] if item["selected"]), None)
        if key == "is_paid":
            title = "الدفع"
            choices[1]["display"] = "تم استلام المبلغ"
            choices[2]["display"] = "لم يُستلم المبلغ"
        if selected:
            active.append({"title": title, "value": selected["display"], "remove": choices[0]["query_string"]})
        fields.append({"title": title, "choices": choices})
    return {"quick": quick, "fields": fields, "active": active, "cl": cl}
