from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import TemplateView, ListView, FormView
from escuela.forms import ClassroomForm, StudentForm, StudentCreateForm
from preguntas.forms import QuestionForm
from .models import AccessGrant, AccessEvent
from .forms import ConsultationAccountForm, GrantForm
from .policy import (CATALOG, LABELS, can_manage, is_consultation, records_for,
                     code_for, granted_codes, allowed_codes)


def audit(actor, teacher, subject, action, detail=None):
    AccessEvent.objects.create(actor=actor, teacher=teacher, subject=str(subject)[:150], action=action, detail=detail or {})


class ConsultationAccess(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and (not request.user.is_active or not is_consultation(request.user)):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class ManagerAccess(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not can_manage(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class Workspace(ConsultationAccess, TemplateView):
    template_name = 'accesos/home.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        rows = []
        grants = AccessGrant.objects.filter(profile__user=self.request.user, active=True).select_related('teacher')
        visible = set()
        for grant in grants:
            codes = allowed_codes(grant)
            if codes:
                rows.append({'teacher': grant.teacher, 'permissions': [LABELS[c] for c in sorted(codes)]})
                visible.update(k for k in CATALOG if code_for(k, 'view') in codes)
        ctx.update(grants=rows, sections=[(k, CATALOG[k][4]) for k in CATALOG if k in visible])
        return ctx


class Grants(ManagerAccess, ListView):
    model = AccessGrant
    template_name = 'accesos/grants.html'
    paginate_by = 25

    def get_queryset(self):
        qs = AccessGrant.objects.select_related('profile__user', 'teacher').order_by('pk')
        return qs if self.request.user.is_superuser else qs.filter(teacher=self.request.user)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        events = AccessEvent.objects.select_related('actor', 'teacher')
        if not self.request.user.is_superuser:
            events = events.filter(teacher=self.request.user)
        ctx['events'] = events[:30]
        return ctx


class AccountCreate(ManagerAccess, FormView):
    form_class = ConsultationAccountForm
    template_name = 'accesos/form.html'
    success_url = reverse_lazy('accesos:grants')
    extra_context = {'title': 'Crear cuenta de consulta', 'hint': 'No obtiene acceso a registros hasta que se le asigne un profesor y permisos. Entrega sus credenciales de forma privada.'}

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.is_superuser:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    @transaction.atomic
    def form_valid(self, form):
        user = form.save()
        audit(self.request.user, None, user.username, 'Crear cuenta de consulta')
        messages.success(self.request, 'Cuenta creada. Ahora asigna sus accesos.')
        return super().form_valid(form)


class GrantEdit(ManagerAccess, View):
    def instance(self, pk, lock=False):
        qs = AccessGrant.objects.all()
        if lock:
            qs = qs.select_for_update()
        if not self.request.user.is_superuser:
            qs = qs.filter(teacher=self.request.user)
        return get_object_or_404(qs, pk=pk) if pk else None

    def get(self, request, pk=None):
        return render(request, 'accesos/form.html', {'form': GrantForm(actor=request.user, instance=self.instance(pk)), 'title': 'Configurar acceso', 'hint': 'Cada asignación afecta únicamente a los registros de un profesor. Desmarca Acceso habilitado para revocar toda esta asignación.'})

    @transaction.atomic
    def post(self, request, pk=None):
        obj = self.instance(pk, lock=True)
        before = list(obj.permissions.values_list('pk', flat=True)) if obj else []
        form = GrantForm(request.POST, actor=request.user, instance=obj)
        if form.is_valid():
            grant = form.save()
            audit(request.user, grant.teacher, grant.profile.user.username, 'Actualizar acceso', {'active': grant.active, 'before_permission_ids': before, 'after_permission_ids': list(grant.permissions.values_list('pk', flat=True))})
            messages.success(request, 'Acceso actualizado. Se aplica en la próxima solicitud del usuario.')
            return redirect('accesos:grants')
        return render(request, 'accesos/form.html', {'form': form, 'title': 'Configurar acceso'})


class EntityAccess(ConsultationAccess):
    def dispatch(self, request, *args, **kwargs):
        self.key = kwargs.get('entity')
        if self.key not in CATALOG:
            raise Http404
        return super().dispatch(request, *args, **kwargs)

    def record(self):
        try:
            return get_object_or_404(records_for(self.request.user, self.key), pk=self.kwargs['pk'])
        except (ValidationError, ValueError, TypeError):
            raise Http404

    def owner(self, obj):
        if self.key == 'historial':
            return obj.student.teacher
        return obj.author if self.key == 'preguntas' else obj.teacher

    def require_action(self, teacher_id, action, lock=False):
        if lock:
            # La edición y la revocación toman el mismo bloqueo de asignación.
            get_object_or_404(AccessGrant.objects.select_for_update(), profile__user=self.request.user, teacher_id=teacher_id)
        codes = granted_codes(self.request.user, teacher_id)
        if code_for(self.key, 'view') not in codes or code_for(self.key, action) not in codes:
            raise PermissionDenied


class Records(EntityAccess, ListView):
    template_name = 'accesos/records.html'
    paginate_by = 25

    def get_queryset(self):
        qs = records_for(self.request.user, self.key)
        if self.key == 'historial':
            return qs.select_related('student', 'student__user', 'category').order_by('-created_at')
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        creators = []
        if self.key != 'historial':
            for grant in AccessGrant.objects.filter(profile__user=self.request.user, active=True).select_related('teacher'):
                codes = allowed_codes(grant)
                if {code_for(self.key, 'view'), code_for(self.key, 'add')} <= codes:
                    creators.append(grant.teacher)
        ctx.update(entity=self.key, title=CATALOG[self.key][4], creators=creators)
        return ctx


class RecordDetail(EntityAccess, TemplateView):
    template_name = 'accesos/detail.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        obj = self.record()
        teacher = self.owner(obj)
        codes = granted_codes(self.request.user, teacher.pk)
        # Lista explícita: nunca tokens, contraseñas, códigos de vinculación o invitaciones.
        fields = {
            'grupos': ['name', 'active'],
            'alumnos': ['name', 'age', 'category', 'difficulty', 'active'],
            'preguntas': ['text', 'subject', 'category', 'difficulty', 'topic', 'option_a', 'option_b', 'option_c', 'option_d', 'correct', 'explanation', 'status'],
            'historial': ['student', 'category', 'mode', 'state', 'score', 'current', 'total_questions', 'created_at', 'finished_at'],
        }[self.key]
        rows = []
        for name in fields:
            field = obj._meta.get_field(name)
            display = getattr(obj, 'get_'+name+'_display', None)
            rows.append((field.verbose_name, display() if display else getattr(obj, name)))
        children = []
        if self.key == 'grupos' and 'escuela.view_student' in codes:
            children = list(records_for(self.request.user, 'alumnos').filter(classrooms=obj))
        if self.key == 'alumnos' and 'juego.view_attempt' in codes:
            ctx['attempts'] = records_for(self.request.user, 'historial').filter(student=obj).order_by('-created_at')[:30]
        if self.key == 'historial':
            # Consulta pura: no invoca game.status/sync ni revela respuestas de preguntas pendientes.
            ctx['answers'] = obj.items.filter(answered_at__isnull=False).order_by('position')
        ctx.update(object=obj, teacher=teacher, rows=rows, children=children, entity=self.key,
                   editable=self.key != 'historial' and code_for(self.key, 'change') in codes,
                   archivable=self.key != 'historial' and code_for(self.key, 'delete') in codes)
        return ctx


class RecordEdit(EntityAccess, View):
    def prepare(self, teacher_id=None, lock=False):
        if self.key == 'historial':
            raise PermissionDenied
        self.obj = self.record() if 'pk' in self.kwargs else None
        self.teacher_id = self.owner(self.obj).pk if self.obj else teacher_id
        self.require_action(self.teacher_id, 'change' if self.obj else 'add', lock=lock)
        from django.contrib.auth import get_user_model
        self.teacher = get_object_or_404(get_user_model(), pk=self.teacher_id)

    def form(self, data=None):
        codes = granted_codes(self.request.user, self.teacher_id)
        if self.key == 'grupos':
            form = ClassroomForm(data, instance=self.obj)
        elif self.key == 'preguntas':
            form = QuestionForm(data, instance=self.obj)
        elif self.obj:
            form = StudentForm(data, instance=self.obj, operator=self.teacher)
            if 'escuela.view_classroom' not in codes:
                form.fields.pop('classrooms', None)
        else:
            form = StudentCreateForm(data, operator=self.teacher)
            if 'escuela.add_classroom' not in codes:
                form.fields.pop('new_group', None)
            if 'escuela.view_classroom' not in codes:
                form.fields.pop('classroom', None)
        # Cambiar el estado también requiere el permiso de archivar.
        if code_for(self.key, 'delete') not in codes:
            form.fields.pop('active', None)
        return form

    def get(self, request, teacher=None, **kwargs):
        self.prepare(teacher)
        return render(request, 'accesos/form.html', {'form': self.form(), 'title': ('Editar ' if self.obj else 'Crear ') + CATALOG[self.key][4], 'hint': f'Registros de {self.teacher}.', 'cancel_url': reverse_lazy('accesos:records', args=[self.key])})

    @transaction.atomic
    def post(self, request, teacher=None, **kwargs):
        self.prepare(teacher, lock=True)
        form = self.form(request.POST)
        if form.is_valid():
            if self.key == 'alumnos':
                obj = form.save()
            else:
                obj = form.save(commit=False)
                if self.key == 'grupos':
                    obj.teacher = self.teacher
                else:
                    obj.author = self.teacher
                    obj.status = 'draft'
                obj.save()
                form.save_m2m()
            audit(request.user, self.teacher, obj.pk, ('Editar ' if self.obj else 'Crear ') + self.key)
            return redirect('accesos:detail', entity=self.key, pk=obj.pk)
        return render(request, 'accesos/form.html', {'form': form, 'title': 'Revisa los datos'})


class RecordArchive(EntityAccess, View):
    def prepare(self, lock=False):
        if self.key == 'historial':
            raise PermissionDenied
        obj = self.record()
        self.require_action(self.owner(obj).pk, 'delete', lock=lock)
        if self.key == 'alumnos' and obj.self_registered:
            raise PermissionDenied('Las cuentas independientes no se archivan desde accesos delegados.')
        return obj

    def get(self, request, **kwargs):
        return render(request, 'accesos/archive.html', {'object': self.prepare()})

    @transaction.atomic
    def post(self, request, **kwargs):
        obj = self.prepare(lock=True)
        if self.key == 'preguntas':
            obj.status = 'retired'
            obj.save(update_fields=['status'])
        else:
            obj.active = False
            obj.save(update_fields=['active'])
        audit(request.user, self.owner(obj), obj.pk, 'Archivar '+self.key)
        messages.success(request, 'Registro archivado. Se conserva el historial.')
        return redirect('accesos:records', entity=self.key)
