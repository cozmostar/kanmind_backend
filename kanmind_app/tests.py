from datetime import date

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import Board, Comment, Task

User = get_user_model()


class KanmindAPITests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            email='alice@example.com',
            fullname='Alice Example',
            password='password123',
        )
        self.bob = User.objects.create_user(
            email='bob@example.com',
            fullname='Bob Builder',
            password='password123',
        )
        self.charlie = User.objects.create_user(
            email='charlie@example.com',
            fullname='Charlie Reviewer',
            password='password123',
        )
        self.alice_token = Token.objects.create(user=self.alice)
        Token.objects.create(user=self.bob)
        Token.objects.create(user=self.charlie)

        self.board = Board.objects.create(title='KanMind Board', owner=self.alice)
        self.board.members.add(self.alice, self.bob)
        self.task = Task.objects.create(
            board=self.board,
            title='Build API',
            description='Implement KanMind backend',
            status=Task.STATUS_TODO,
            priority=Task.PRIORITY_HIGH,
            assignee=self.bob,
            reviewer=self.charlie,
            due_date=date(2026, 6, 30),
            created_by=self.alice,
        )
        self.comment = Comment.objects.create(
            task=self.task,
            author=self.alice,
            content='Initial note',
        )

    def auth(self, user=None):
        token = (user or self.alice).auth_token.key
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token}')

    def test_registration_returns_token_and_user_data(self):
        response = self.client.post(
            '/api/registration/',
            {
                'fullname': 'New User',
                'email': 'new@example.com',
                'password': 'password123',
                'repeated_password': 'password123',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertIn('token', response.data)
        self.assertEqual(response.data['fullname'], 'New User')
        self.assertEqual(response.data['email'], 'new@example.com')
        self.assertTrue(User.objects.filter(email='new@example.com').exists())

    def test_login_returns_token_and_user_data(self):
        response = self.client.post(
            '/api/login/',
            {'email': 'alice@example.com', 'password': 'password123'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['email'], 'alice@example.com')
        self.assertEqual(response.data['fullname'], 'Alice Example')
        self.assertIn('token', response.data)

    def test_email_check_requires_auth_and_returns_user(self):
        response = self.client.get('/api/email-check/?email=bob@example.com')
        self.assertEqual(response.status_code, 401)

        self.auth()
        response = self.client.get('/api/email-check/?email=bob@example.com')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['email'], 'bob@example.com')
        self.assertEqual(response.data['fullname'], 'Bob Builder')

    def test_board_list_summary_and_detail(self):
        self.auth()
        response = self.client.get('/api/boards/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        board = response.data[0]
        self.assertEqual(board['title'], 'KanMind Board')
        self.assertEqual(board['member_count'], 2)
        self.assertEqual(board['ticket_count'], 1)
        self.assertEqual(board['tasks_to_do_count'], 1)
        self.assertEqual(board['tasks_high_prio_count'], 1)
        self.assertEqual(board['owner_id'], self.alice.id)

        response = self.client.get(f'/api/boards/{self.board.id}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['title'], 'KanMind Board')
        self.assertEqual(len(response.data['members']), 2)
        self.assertEqual(len(response.data['tasks']), 1)
        self.assertEqual(response.data['tasks'][0]['comments_count'], 1)

    def test_board_create_update_and_delete(self):
        self.auth()
        response = self.client.post(
            '/api/boards/',
            {'title': 'New Board', 'members': [self.bob.id]},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['title'], 'New Board')
        self.assertEqual(response.data['member_count'], 2)

        board_id = response.data['id']
        patch_response = self.client.patch(
            f'/api/boards/{board_id}/',
            {'title': 'Updated Board'},
            format='json',
        )
        self.assertEqual(patch_response.status_code, 200)
        self.assertEqual(patch_response.data['title'], 'Updated Board')

        delete_response = self.client.delete(f'/api/boards/{board_id}/')
        self.assertEqual(delete_response.status_code, 204)
        self.assertFalse(Board.objects.filter(id=board_id).exists())

    def test_board_delete_for_non_owner_forbidden(self):
        self.auth(self.bob)
        response = self.client.delete(f'/api/boards/{self.board.id}/')
        self.assertEqual(response.status_code, 403)

    def test_task_endpoints_and_filters(self):
        self.auth(self.bob)
        response = self.client.get('/api/tasks/assigned-to-me/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['title'], 'Build API')

        response = self.client.get('/api/tasks/reviewing/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

        self.auth(self.charlie)
        response = self.client.get('/api/tasks/reviewing/')
        self.assertEqual(len(response.data), 1)

    def test_task_create_update_delete(self):
        self.auth()
        response = self.client.post(
            '/api/tasks/',
            {
                'board': self.board.id,
                'title': 'New Task',
                'description': 'Details',
                'status': 'in-progress',
                'priority': 'medium',
                'assignee_id': self.bob.id,
                'reviewer_id': self.charlie.id,
                'due_date': '2026-07-01',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        task_id = response.data['id']
        self.assertEqual(response.data['board'], self.board.id)
        self.assertEqual(response.data['comments_count'], 0)
        self.assertEqual(response.data['assignee']['id'], self.bob.id)

        patch_response = self.client.patch(
            f'/api/tasks/{task_id}/',
            {'status': 'done'},
            format='json',
        )
        self.assertEqual(patch_response.status_code, 200)
        self.assertEqual(patch_response.data['status'], 'done')

        delete_response = self.client.delete(f'/api/tasks/{task_id}/')
        self.assertEqual(delete_response.status_code, 204)
        self.assertFalse(Task.objects.filter(id=task_id).exists())

    def test_task_comments(self):
        self.auth()
        response = self.client.get(f'/api/tasks/{self.task.id}/comments/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['author'], 'Alice Example')

        response = self.client.post(
            f'/api/tasks/{self.task.id}/comments/',
            {'content': 'Looks good.'},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['author'], 'Alice Example')

        comment_id = response.data['id']
        delete_response = self.client.delete(f'/api/tasks/{self.task.id}/comments/{comment_id}/')
        self.assertEqual(delete_response.status_code, 204)

    def test_comment_delete_by_board_owner_or_author(self):
        other_comment = Comment.objects.create(task=self.task, author=self.bob, content='Review this')
        self.auth()
        response = self.client.delete(f'/api/tasks/{self.task.id}/comments/{other_comment.id}/')
        self.assertEqual(response.status_code, 204)

    def test_unauthorized_board_access(self):
        self.client.credentials()
        response = self.client.get('/api/boards/')
        self.assertEqual(response.status_code, 401)
