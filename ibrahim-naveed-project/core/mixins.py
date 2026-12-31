from django import forms


class BootstrapFormMixin:
    """Apply Bootstrap 5 classes, aria-describedby, and invalid state styling to form fields."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_field_styles()

    def full_clean(self):
        super().full_clean()
        self._apply_field_styles()

    def _apply_field_styles(self):
        errors = self._errors or {}
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, forms.HiddenInput):
                continue

            existing = widget.attrs.get('class', '')
            if isinstance(
                widget,
                (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple),
            ):
                base_cls = 'form-check-input'
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                base_cls = 'form-select'
            else:
                base_cls = 'form-control'

            classes = f'{existing} {base_cls}'.strip()
            has_errors = self.is_bound and bool(errors.get(name))
            if has_errors:
                classes = f'{classes} is-invalid'.strip()
            widget.attrs['class'] = classes

            # Wire aria-describedby to the rendered help and error containers.
            field_id = self[name].id_for_label
            described_by = []
            if field.help_text:
                described_by.append(f'{field_id}_help')
            if has_errors:
                described_by.append(f'{field_id}_errors')
            if described_by:
                widget.attrs['aria-describedby'] = ' '.join(described_by)
