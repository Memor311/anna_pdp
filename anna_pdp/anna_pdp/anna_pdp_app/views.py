from django.shortcuts import render, get_object_or_404, redirect
from django.utils import timezone
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.models import User
from .forms import CustomUserCreationForm, CustomAuthenticationForm, StudentProfileForm
from .decorators import admin_required, client_required
from django.db.models import F
from .models import Grant, Event, Registration, Application, GrantType, EventType, GrantStatus, EventStatus, Student

# --- Главная страница ---
def index(request):
    upcoming_events = Event.objects.filter(
        start_date__gte=timezone.now().date(),
    ).exclude(status__code='cancelled').select_related('event_type', 'status').order_by('start_date')[:8]
    context = {
        'upcoming_events': upcoming_events,
    }
    return render(request, 'main/index.html', context)


def grant_list(request):
    """Список всех грантов"""
    grants = Grant.objects.filter(
        status__code='open'
    ).select_related('grant_type').order_by('-created_at')
    
    context = {
        'grants': grants,
        'title': 'Все гранты'
    }
    return render(request, 'main/grant_list.html', context)

def event_list(request):
    """Список всех мероприятий"""
    events = Event.objects.filter(
        start_date__gte=timezone.now().date()
    ).exclude(status__code='cancelled').select_related('event_type').order_by('start_date')
    context = {
        'events': events,
        'title': 'Календарь событий'
    }
    return render(request, 'main/event_list.html', context)

def grant_detail(request, pk):
    """Детальная страница гранта"""
    grant = get_object_or_404(Grant, pk=pk)
    
    # Проверяем, есть ли уже заявка от текущего пользователя
    has_applied = False
    existing_application = None
    
    if request.user.is_authenticated:
        try:
            student = request.user.student_profile
            existing_application = Application.objects.filter(
                student=student, 
                grant=grant
            ).first()
            
            if existing_application:
                has_applied = True
        except Student.DoesNotExist:
            pass  # если нет профиля студента — просто не показываем кнопку подачи

    context = {
        'grant': grant,
        'has_applied': has_applied,
        'existing_application': existing_application,
    }
    return render(request, 'main/grant_detail.html', context)


def event_detail(request, pk):
    """Детальная страница мероприятия"""
    event = get_object_or_404(Event, pk=pk)
    
    # Проверяем, зарегистрирован ли текущий пользователь (если авторизован)
    is_registered = False
    if request.user.is_authenticated:
        try:
            student = request.user.student_profile
            is_registered = Registration.objects.filter(
                student=student, 
                event=event
            ).exists()
        except Student.DoesNotExist:
            pass  # если нет профиля — просто не зарегистрирован

    context = {
        'event': event,
        'is_registered': is_registered,  # ← вот ключевая переменная!
    }
    return render(request, 'main/event_detail.html', context)

@login_required
def event_register(request, pk):
    """Регистрация студента на мероприятие"""
    event = get_object_or_404(Event, pk=pk)
    
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, 'У вас нет профиля студента.')
        return redirect('account_dashboard')

    # Проверка: не зарегистрирован ли уже
    if Registration.objects.filter(student=student, event=event).exists():
        messages.warning(request, 'Вы уже зарегистрированы на это мероприятие.')
        return redirect('event_detail', pk=pk)

    # Проверка: есть ли места
    if event.max_participants > 0 and event.current_participants >= event.max_participants:
        messages.error(request, 'К сожалению, места на это мероприятие закончились.')
        return redirect('event_detail', pk=pk)

    # Создание регистрации
    Registration.objects.create(
        student=student,
        event=event,
        attendance_status='registered'
    )
    
    # Атомарное увеличение счётчика участников
    Event.objects.filter(pk=pk).update(current_participants=F('current_participants') + 1)

    messages.success(request, f'Вы успешно зарегистрировались на "{event.title}"!')
    return redirect('event_detail', pk=pk)


@login_required
def event_unregister(request, pk):
    """Отмена регистрации на мероприятие"""
    event = get_object_or_404(Event, pk=pk)
    
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, 'У вас нет профиля студента.')
        return redirect('account_dashboard')

    # Ищем регистрацию
    registration = Registration.objects.filter(student=student, event=event).first()
    
    if not registration:
        messages.warning(request, 'Вы не зарегистрированы на это мероприятие.')
        return redirect('event_detail', pk=pk)

    # Удаляем регистрацию
    registration.delete()
    
    # Атомарное уменьшение счётчика участников (не меньше 0)
    Event.objects.filter(pk=pk, current_participants__gt=0).update(
        current_participants=F('current_participants') - 1
    )

    messages.success(request, f'Регистрация на "{event.title}" отменена.')
    return redirect('event_detail', pk=pk)

@login_required
def apply_for_grant(request, pk):
    grant = get_object_or_404(Grant, pk=pk)
    
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, 'У вас нет профиля студента.')
        return redirect('account_dashboard')

    if request.method == 'POST':
        if grant.deadline < timezone.now().date():
            messages.error(request, 'Срок подачи заявок истек.')
            return redirect('grant_detail', pk=pk)
        
        # Создаём заявку
        Application.objects.create(
            student=student,
            grant=grant,
            status='submitted',
            submitted_at=timezone.now()
        )
        
        messages.success(request, 'Заявка успешно подана!')
        return redirect('grant_detail', pk=pk)
    
    # Если GET — показываем форму (или редиректим)
    return redirect('grant_detail', pk=pk)

def register_view(request):
    if request.user.is_authenticated:
        return redirect('index')
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            try:
                user = form.save(commit=False)
                user.username = user.username.lower().strip()
                user.email = user.email.lower().strip()
                user.first_name = form.cleaned_data.get('first_name', '').strip()
                user.last_name = form.cleaned_data.get('last_name', '').strip()
                user.save()
                student, created = Student.objects.get_or_create(
                    user=user,
                    defaults={
                        'first_name': user.first_name,
                        'last_name': user.last_name,
                        'email': user.email,
                        'phone': '',
                        'university': 'Не указан',
                        'faculty': '',
                        'graduation_year': 2026,})
                if not created:
                    student.first_name = user.first_name
                    student.last_name = user.last_name
                    student.email = user.email
                    student.university = 'Не указан'
                    student.faculty = ''
                    student.graduation_year = 2026
                    student.save()
                login(request, user)
                messages.success(request, f'Добро пожаловать, {user.first_name}!')
                return redirect('index')
            except Exception as e:
                messages.error(request, f'Ошибка при регистрации: {str(e)}')
    else:
        form = CustomUserCreationForm()

    return render(request, 'auth/register.html', {'form': form})

def login_view(request):
    if request.user.is_authenticated:
        return redirect('index')
    
    if request.method == 'POST':
        form = CustomAuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(username=username, password=password)
            if user is not None:
                login(request, user)
                messages.info(request, f"Вы вошли как {username}.")
                return redirect('index')
    else:
        form = CustomAuthenticationForm()
    
    return render(request, 'auth/login.html', {'form': form})

@login_required
def logout_view(request):
    logout(request)
    messages.info(request, "Вы вышли из системы.")
    return redirect('index')

# --- Admin Views (Требуют прав админа) ---

@admin_required
def admin_dashboard(request):
    """Панель администратора"""
    total_events = Event.objects.count()
    total_grants = Grant.objects.count()
    context = {
        'total_events': total_events,
        'total_grants': total_grants
    }
    return render(request, 'admin/custom_dashboard.html', context)

@admin_required
def manage_users(request):
    """Управление пользователями (пример)"""
    users = User.objects.all()
    return render(request, 'admin/manage_users.html', {'users': users})

@admin_required
def admin_grant_list(request):
    grants = Grant.objects.all().select_related('grant_type', 'status').order_by('-created_at')
    return render(request, 'admin/grants/list.html', {'grants': grants})

@admin_required
def admin_grant_create(request):
    if request.method == 'POST':
        title = request.POST.get('title')
        description = request.POST.get('description')
        grant_type_id = request.POST.get('grant_type')
        status_id = request.POST.get('status')
        amount_min = request.POST.get('amount_min')
        amount_max = request.POST.get('amount_max')
        deadline = request.POST.get('deadline')

        if title and grant_type_id:
            Grant.objects.create(
                title=title,
                description=description,
                grant_type_id=grant_type_id,
                status_id=status_id,
                amount_min=amount_min,
                amount_max=amount_max,
                deadline=deadline
            )
            messages.success(request, 'Грант успешно создан.')
            return redirect('admin_grant_list')
    
    types = GrantType.objects.all()
    statuses = GrantStatus.objects.all()
    return render(request, 'admin/grants/form.html', {'types': types, 'statuses': statuses, 'mode': 'create'})

@admin_required
def admin_grant_edit(request, pk):
    grant = get_object_or_404(Grant, pk=pk)
    
    if request.method == 'POST':
        grant.title = request.POST.get('title')
        grant.description = request.POST.get('description')
        grant.grant_type_id = request.POST.get('grant_type')
        grant.status_id = request.POST.get('status')
        grant.amount_min = request.POST.get('amount_min')
        grant.amount_max = request.POST.get('amount_max')
        grant.deadline = request.POST.get('deadline')
        grant.save()
        messages.success(request, 'Грант обновлен.')
        return redirect('admin_grant_list')

    types = GrantType.objects.all()
    statuses = GrantStatus.objects.all()
    return render(request, 'admin/grants/form.html', {
        'grant': grant, 
        'types': types, 
        'statuses': statuses, 
        'mode': 'edit'
    })

@admin_required
def admin_grant_delete(request, pk):
    grant = get_object_or_404(Grant, pk=pk)
    if request.method == 'POST':
        grant.delete()
        messages.success(request, 'Грант удален.')
    return redirect('admin_grant_list')


# --- ADMIN: EVENTS CRUD ---

@admin_required
def admin_event_list(request):
    events = Event.objects.all().select_related('event_type', 'status').order_by('-start_date')
    return render(request, 'admin/events/list.html', {'events': events})

@admin_required
def admin_event_create(request):
    if request.method == 'POST':
        title = request.POST.get('title')
        description = request.POST.get('description')
        event_type_id = request.POST.get('event_type')
        status_id = request.POST.get('status')
        start_date = request.POST.get('start_date')
        end_date = request.POST.get('end_date')
        location = request.POST.get('location')
        max_participants = request.POST.get('max_participants')
        budget = request.POST.get('budget')

        if title and event_type_id:
            Event.objects.create(
                title=title,
                description=description,
                event_type_id=event_type_id,
                status_id=status_id,
                start_date=start_date,
                end_date=end_date,
                location=location,
                max_participants=max_participants or 0,
                budget=budget or 0
            )
            messages.success(request, 'Мероприятие создано.')
            return redirect('admin_event_list')

    types = EventType.objects.all()
    statuses = EventStatus.objects.all()
    return render(request, 'admin/events/form.html', {'types': types, 'statuses': statuses, 'mode': 'create'})

@admin_required
def admin_event_edit(request, pk):
    event = get_object_or_404(Event, pk=pk)
    
    if request.method == 'POST':
        event.title = request.POST.get('title')
        event.description = request.POST.get('description')
        event.event_type_id = request.POST.get('event_type')
        event.status_id = request.POST.get('status')
        event.start_date = request.POST.get('start_date')
        event.end_date = request.POST.get('end_date')
        event.location = request.POST.get('location')
        event.max_participants = request.POST.get('max_participants') or 0
        event.budget = request.POST.get('budget') or 0
        event.save()
        messages.success(request, 'Мероприятие обновлено.')
        return redirect('admin_event_list')

    types = EventType.objects.all()
    statuses = EventStatus.objects.all()
    return render(request, 'admin/events/form.html', {
        'event': event, 
        'types': types, 
        'statuses': statuses, 
        'mode': 'edit'
    })

@admin_required
def admin_event_delete(request, pk):
    event = get_object_or_404(Event, pk=pk)
    if request.method == 'POST':
        event.delete()
        messages.success(request, 'Мероприятие удалено.')
    return redirect('admin_event_list')

@login_required
def my_applications(request):
    """Страница 'Мои заявки'"""
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, 'У вас нет профиля студента.')
        return redirect('account_dashboard')

    applications = Application.objects.filter(student=student).select_related('grant').order_by('-submitted_at')
    
    context = {
        'applications': applications,
        'active_tab': 'applications'  # для подсветки активной вкладки
    }
    return render(request, 'auth/my_applications.html', context)


@login_required
def settings(request):
    """Страница 'Настройки' профиля"""
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, 'У вас нет профиля студента.')
        return redirect('account_dashboard')

    if request.method == 'POST':
        form = StudentProfileForm(request.POST, instance=student)
        if form.is_valid():
            form.save()
            messages.success(request, 'Профиль успешно обновлён.')
            return redirect('settings')
    else:
        form = StudentProfileForm(instance=student)

    context = {
        'form': form,
        'active_tab': 'settings'  # для подсветки активной вкладки
    }
    return render(request, 'auth/settings.html', context)


@login_required
def client_dashboard(request):
    """Главная страница личного кабинета — по умолчанию показывает заявки"""
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, 'У вас нет профиля студента.')
        return redirect('index')

    applications = Application.objects.filter(student=student).select_related('grant').order_by('-submitted_at')
    
    context = {
        'applications': applications,
        'active_tab': 'applications',  # по умолчанию
        'student': student,
    }
    return render(request, 'auth/dashboard.html', context)


@login_required
def my_applications(request):
    """Страница 'Мои заявки' — внутри dashboard"""
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, 'У вас нет профиля студента.')
        return redirect('account_dashboard')

    applications = Application.objects.filter(student=student).select_related('grant').order_by('-submitted_at')
    
    context = {
        'applications': applications,
        'active_tab': 'applications',
        'student': student,
    }
    return render(request, 'auth/dashboard.html', context)  # ← тот же шаблон!


@login_required
def settings(request):
    try:
        student = request.user.student_profile
    except Student.DoesNotExist:
        messages.error(request, 'У вас нет профиля студента.')
        return redirect('account_dashboard')

    if request.method == 'POST':
        form = StudentProfileForm(request.POST, instance=student)
        if form.is_valid():
            # Сохраняем изменения ТОЛЬКО в профиль студента
            form.save() 
            
            # Опционально: Если вы ХОТИТЕ синхронизировать имя и в User (не обязательно, если сделали Шаг 1)
            user = request.user
            user.first_name = form.cleaned_data['first_name']
            user.last_name = form.cleaned_data['last_name']
            user.save()

            messages.success(request, 'Профиль успешно обновлён.')
            return redirect('settings')
    else:
        form = StudentProfileForm(instance=student)

    context = {
        'form': form,
        'active_tab': 'settings',
    }
    return render(request, 'auth/dashboard.html', context)

def about_page(request):
    """Страница 'О компании'"""
    return render(request, 'main/about.html')