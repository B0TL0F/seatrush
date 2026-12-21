{{- define "seatrush.labels" -}}
app.kubernetes.io/part-of: seatrush
app.kubernetes.io/managed-by: {{ .Release.Service }}
seatrush/env: {{ .Values.env }}
{{- end }}
