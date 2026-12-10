from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError

from .models import Meeting, MeetingFile, MeetingParticipant
from .validators import validate_audio_upload, validate_transcript_upload


class BootstrapFormMixin:
    def _bootstrapify(self):
        for name, field in self.fields.items():
            widget = field.widget
            existing = widget.attrs.get("class", "")
            if isinstance(widget, forms.CheckboxInput):
                classes = "form-check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                classes = "form-select"
            elif isinstance(widget, forms.Textarea):
                classes = "form-control"
            else:
                classes = "form-control"
            widget.attrs["class"] = f"{existing} {classes}".strip()


class MeetingForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Meeting
        fields = ["title", "description", "meeting_date", "start_time", "end_time", "location", "status"]
        widgets = {
            "meeting_date": forms.DateInput(attrs={"type": "date"}),
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
            "description": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._bootstrapify()

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("start_time")
        end = cleaned.get("end_time")
        if start and end and end < start:
            self.add_error("end_time", "End time must be after or equal to start time.")
        return cleaned


class ParticipantForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = MeetingParticipant
        fields = ["name", "email", "role_title"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._bootstrapify()
        self.fields["name"].required = True
        self.fields["email"].required = False

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if not name:
            raise ValidationError("Participant name is required.")
        return name

    def clean_email(self):
        return (self.cleaned_data.get("email") or "").strip().lower()


class MeetingFileUploadForm(BootstrapFormMixin, forms.Form):
    file_type = forms.ChoiceField(choices=MeetingFile.FileType.choices)
    file = forms.FileField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._bootstrapify()

    def clean(self):
        cleaned = super().clean()
        file_type = cleaned.get("file_type")
        uploaded = cleaned.get("file")
        if not file_type or not uploaded:
            return cleaned
        try:
            if file_type == MeetingFile.FileType.AUDIO:
                validate_audio_upload(uploaded)
            elif file_type == MeetingFile.FileType.TRANSCRIPT:
                validate_transcript_upload(uploaded)
            else:
                raise ValidationError("Invalid file type.")
        except ValidationError as exc:
            self.add_error("file", exc)
        return cleaned
