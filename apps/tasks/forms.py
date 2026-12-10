from __future__ import annotations
from django import forms
from django.contrib.auth import get_user_model
from .models import Task, TaskComment

User = get_user_model()

class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ['title', 'description', 'assigned_to', 'due_date', 'original_deadline_text', 'priority', 'status']
        widgets = {'due_date': forms.DateInput(attrs={'type': 'date'}), 'description': forms.Textarea(attrs={'rows': 4})}
    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = User.objects.filter(is_active=True)
        if organization is not None:
            qs = qs.filter(organization=organization)
        self.fields['assigned_to'].queryset = qs.order_by('username')
        self.fields['assigned_to'].required = False
        for f in self.fields.values():
            css = 'form-select' if isinstance(f.widget, forms.Select) else 'form-control'
            f.widget.attrs['class'] = (f.widget.attrs.get('class','') + ' ' + css).strip()

class TaskCommentForm(forms.ModelForm):
    class Meta:
        model = TaskComment
        fields = ['body', 'is_blocker']
        widgets = {'body': forms.Textarea(attrs={'rows': 3, 'class': 'form-control'})}
