from django import forms


class CapacityForm(forms.Form):
    new_capacity = forms.IntegerField(min_value=0)


class AnnouncementForm(forms.Form):
    title = forms.CharField(max_length=200)
    body = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}))
