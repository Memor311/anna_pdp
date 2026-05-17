# models.py
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver


# --- СПРАВОЧНИКИ (Lookup Tables) ---

class EventType(models.Model):
    """Справочник типов мероприятий"""
    name = models.CharField(max_length=100, unique=True, verbose_name="Название типа")
    code = models.SlugField(max_length=50, unique=True, verbose_name="Код (для логики)")
    description = models.TextField(blank=True, verbose_name="Описание")

    class Meta:
        db_table = "event_types"
        verbose_name = "Тип мероприятия"
        verbose_name_plural = "Типы мероприятий"
        ordering = ["name"]

    def __str__(self):
        return self.name


class EventStatus(models.Model):
    """Справочник статусов мероприятий"""
    name = models.CharField(max_length=100, unique=True, verbose_name="Название статуса")
    code = models.SlugField(max_length=50, unique=True, verbose_name="Код")
    color_code = models.CharField(max_length=7, default="#000000", verbose_name="Цвет (hex)") # Для UI

    class Meta:
        db_table = "event_statuses"
        verbose_name = "Статус мероприятия"
        verbose_name_plural = "Статусы мероприятий"
        ordering = ["name"]

    def __str__(self):
        return self.name


class GrantType(models.Model):
    """Справочник типов грантов"""
    name = models.CharField(max_length=100, unique=True, verbose_name="Название типа")
    code = models.SlugField(max_length=50, unique=True, verbose_name="Код")
    description = models.TextField(blank=True, verbose_name="Описание")

    class Meta:
        db_table = "grant_types"
        verbose_name = "Тип гранта"
        verbose_name_plural = "Типы грантов"
        ordering = ["name"]

    def __str__(self):
        return self.name


class GrantStatus(models.Model):
    """Справочник статусов грантов"""
    name = models.CharField(max_length=100, unique=True, verbose_name="Название статуса")
    code = models.SlugField(max_length=50, unique=True, verbose_name="Код")
    is_accepting_applications = models.BooleanField(default=True, verbose_name="Принимает заявки?")

    class Meta:
        db_table = "grant_statuses"
        verbose_name = "Статус гранта"
        verbose_name_plural = "Статусы грантов"
        ordering = ["name"]

    def __str__(self):
        return self.name


# --- ОСНОВНЫЕ СУЩНОСТИ ---

class Student(models.Model):
    """Студент-участник"""
    first_name = models.CharField(max_length=100, verbose_name="Имя")
    last_name = models.CharField(max_length=100, verbose_name="Фамилия")
    email = models.EmailField(verbose_name="Email")
    phone = models.CharField(max_length=20, blank=True, verbose_name="Телефон")
    university = models.CharField(max_length=200, verbose_name="Университет")
    faculty = models.CharField(max_length=200, blank=True, verbose_name="Факультет")
    graduation_year = models.PositiveIntegerField(verbose_name="Год выпуска", default=2026)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='student_profile')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата регистрации")

    class Meta:
        db_table = "students"
        verbose_name = "Студент"
        verbose_name_plural = "Студенты"
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.email})"

class Category(models.Model):
    """Тематическая категория"""
    ENTITY_TYPE_CHOICES = [
        ("event", "Мероприятие"),
        ("grant", "Грант"),
    ]
    name = models.CharField(max_length=100, unique=True, verbose_name="Название")
    description = models.TextField(blank=True, verbose_name="Описание")
    entity_type = models.CharField(max_length=20, choices=ENTITY_TYPE_CHOICES, verbose_name="Тип сущности")

    class Meta:
        db_table = "categories"
        verbose_name = "Категория"
        verbose_name_plural = "Категории"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.get_entity_type_display()})"


class Event(models.Model):
    """Студенческое мероприятие"""
    title = models.CharField(max_length=200, verbose_name="Название")
    description = models.TextField(verbose_name="Описание")
    
    # Связь со справочниками
    event_type = models.ForeignKey(EventType, on_delete=models.PROTECT, related_name="events", verbose_name="Тип")
    status = models.ForeignKey(EventStatus, on_delete=models.PROTECT, related_name="events", verbose_name="Статус")
    
    start_date = models.DateField(verbose_name="Дата начала")
    end_date = models.DateField(verbose_name="Дата окончания")
    location = models.CharField(max_length=200, blank=True, verbose_name="Место проведения")
    max_participants = models.PositiveIntegerField(default=0, verbose_name="Макс. участников")
    current_participants = models.PositiveIntegerField(default=0, editable=False, verbose_name="Текущ. кол-во")
    budget = models.DecimalField(max_digits=12, decimal_places=2, default=0.00, verbose_name="Бюджет")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")
    
    categories = models.ManyToManyField(
        Category, related_name="events", blank=True, verbose_name="Категории",
        limit_choices_to={'entity_type': 'event'} # Ограничение в админке/форме
    )

    class Meta:
        db_table = "events"
        verbose_name = "Мероприятие"
        verbose_name_plural = "Мероприятия"
        ordering = ["-start_date"]

    def __str__(self):
        return self.title


class Grant(models.Model):
    """Грантовая программа"""
    title = models.CharField(max_length=200, verbose_name="Название")
    description = models.TextField(verbose_name="Описание")
    
    # Связь со справочниками
    grant_type = models.ForeignKey(GrantType, on_delete=models.PROTECT, related_name="grants", verbose_name="Тип")
    status = models.ForeignKey(GrantStatus, on_delete=models.PROTECT, related_name="grants", verbose_name="Статус")
    
    amount_min = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Мин. сумма")
    amount_max = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Макс. сумма")
    deadline = models.DateField(verbose_name="Дедлайн подачи")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")
    
    categories = models.ManyToManyField(
        Category, related_name="grants", blank=True, verbose_name="Категории",
        limit_choices_to={'entity_type': 'grant'}
    )

    class Meta:
        db_table = "grants"
        verbose_name = "Грант"
        verbose_name_plural = "Гранты"
        ordering = ["-deadline"]
        constraints = [
            models.CheckConstraint(
                check=models.Q(amount_max__gte=models.F("amount_min")),
                name="grant_amount_max_gte_min",
            )
        ]

    def __str__(self):
        return self.title


class Registration(models.Model):
    """Регистрация студента на мероприятие"""
    ATTENDANCE_STATUS = [
        ("registered", "Зарегистрирован"),
        ("attended", "Присутствовал"),
        ("absent", "Отсутствовал"),
        ("waitlist", "В листе ожидания"),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="registrations", verbose_name="Студент")
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="registrations", verbose_name="Мероприятие")
    registered_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата регистрации")
    attendance_status = models.CharField(max_length=20, choices=ATTENDANCE_STATUS, default="registered", verbose_name="Статус посещения")
    rating = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)], verbose_name="Оценка")
    feedback = models.TextField(blank=True, verbose_name="Отзыв")

    class Meta:
        db_table = "registrations"
        verbose_name = "Регистрация"
        verbose_name_plural = "Регистрации"
        ordering = ["-registered_at"]
        constraints = [
            models.UniqueConstraint(fields=["student", "event"], name="unique_student_event_registration")
        ]

    def __str__(self):
        return f"{self.student} → {self.event}"


class Application(models.Model):
    """Заявка студента на грант"""
    APPLICATION_STATUS = [
        ("draft", "Черновик"),
        ("submitted", "Подана"),
        ("under_review", "На ревью"),
        ("approved", "Одобрена"),
        ("rejected", "Отклонена"),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="applications", verbose_name="Студент")
    grant = models.ForeignKey(Grant, on_delete=models.CASCADE, related_name="applications", verbose_name="Грант")
    submitted_at = models.DateTimeField(null=True, blank=True, verbose_name="Дата подачи")
    proposal = models.TextField(verbose_name="Проектное предложение")
    status = models.CharField(max_length=20, choices=APPLICATION_STATUS, default="draft", verbose_name="Статус")
    awarded_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="Присуждённая сумма")
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="Дата рассмотрения")

    class Meta:
        db_table = "applications"
        verbose_name = "Заявка на грант"
        verbose_name_plural = "Заявки на гранты"
        ordering = ["-submitted_at"]
        constraints = [
            models.UniqueConstraint(fields=["student", "grant"], name="unique_student_grant_application")
        ]

    def __str__(self):
        return f"Заявка #{self.pk}: {self.student} → {self.grant}"


class Organization(models.Model):
    """Партнёрская организация / Спонсор"""
    ORG_TYPE = [
        ("university", "Университет"),
        ("company", "Компания"),
        ("ngo", "НКО / Фонд"),
        ("government", "Гос. орган"),
        ("other", "Другое"),
    ]

    name = models.CharField(max_length=200, unique=True, verbose_name="Название")
    org_type = models.CharField(max_length=50, choices=ORG_TYPE, verbose_name="Тип")
    contact_person = models.CharField(max_length=150, blank=True, verbose_name="Контактное лицо")
    email = models.EmailField(blank=True, verbose_name="Email")
    phone = models.CharField(max_length=20, blank=True, verbose_name="Телефон")
    website = models.URLField(blank=True, verbose_name="Сайт")

    class Meta:
        db_table = "organizations"
        verbose_name = "Организация"
        verbose_name_plural = "Организации"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Reviewer(models.Model):
    """Эксперт-рецензент"""
    first_name = models.CharField(max_length=100, verbose_name="Имя")
    last_name = models.CharField(max_length=100, verbose_name="Фамилия")
    email = models.EmailField(unique=True, verbose_name="Email")
    expertise = models.CharField(max_length=200, blank=True, verbose_name="Область экспертизы")
    organization = models.CharField(max_length=200, blank=True, verbose_name="Организация")
    is_active = models.BooleanField(default=True, verbose_name="Активен")

    class Meta:
        db_table = "reviewers"
        verbose_name = "Рецензент"
        verbose_name_plural = "Рецензенты"
        ordering = ["last_name"]

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Review(models.Model):
    """Рецензия на заявку"""
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="reviews", verbose_name="Заявка")
    reviewer = models.ForeignKey(Reviewer, on_delete=models.CASCADE, related_name="reviews", verbose_name="Рецензент")
    score = models.PositiveSmallIntegerField(validators=[MinValueValidator(0), MaxValueValidator(100)], verbose_name="Оценка")
    comments = models.TextField(blank=True, verbose_name="Комментарий")
    reviewed_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата рецензии")

    class Meta:
        db_table = "reviews"
        verbose_name = "Рецензия"
        verbose_name_plural = "Рецензии"
        ordering = ["-reviewed_at"]
        constraints = [
            models.UniqueConstraint(fields=["application", "reviewer"], name="unique_application_reviewer")
        ]

    def __str__(self):
        return f"Рецензия #{self.pk}: {self.reviewer} → {self.application}"


class BudgetItem(models.Model):
    """Финансовая операция (доход/расход)"""
    TRANSACTION_TYPE = [
        ("income", "Доход"),
        ("expense", "Расход"),
    ]
    event = models.ForeignKey(Event, on_delete=models.SET_NULL, null=True, blank=True, related_name="budget_items", verbose_name="Мероприятие")
    grant = models.ForeignKey(Grant, on_delete=models.SET_NULL, null=True, blank=True, related_name="budget_items", verbose_name="Грант")
    organization = models.ForeignKey(Organization, on_delete=models.SET_NULL, null=True, blank=True, related_name="budget_items", verbose_name="Организация")
    amount = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="Сумма")
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_TYPE, verbose_name="Тип операции")
    transaction_date = models.DateField(default=timezone.now, verbose_name="Дата операции")
    description = models.TextField(blank=True, verbose_name="Описание")
    class Meta:
        db_table = "budget_items"
        verbose_name = "Финансовая операция"
        verbose_name_plural = "Финансовые операции"
        ordering = ["-transaction_date"]
    def __str__(self):
        related = self.event or self.grant or self.organization
        return f"{self.get_transaction_type_display()}: {self.amount} → {related}"
    def clean(self):
        related_count = sum(1 for fk in [self.event, self.grant, self.organization] if fk is not None)
        if related_count != 1:
            raise ValidationError("Необходимо указать ровно одну сущность: мероприятие, грант или организацию.")
@receiver(post_save, sender=User)
def create_student_profile(sender, instance, created, **kwargs):
    if created:
        Student.objects.create(user=instance)
@receiver(post_save, sender=User)
def save_student_profile(sender, instance, **kwargs):
    instance.student_profile.save()