from django.contrib import admin

from .models import Board, Comment, Task, UserAccount

admin.site.register(UserAccount)
admin.site.register(Board)
admin.site.register(Task)
admin.site.register(Comment)
