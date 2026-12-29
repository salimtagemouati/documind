"""A generated organization with every kind of access, and the expected answer computed in plain Python.

Used by the SQLite unit tests and by scripts/check_access_control.py on PostgreSQL.
"""
import random
from uuid import UUID

from app.models.models import (
    DOCUMENT_PERMISSIONS,
    Document,
    DocumentPermission,
    DocumentStatus,
    Group,
    GroupMembership,
    Organization,
    OrganizationMembership,
    User,
)


class World:
    """Two organizations, people in none, one or both, groups, and randomly granted documents."""

    def __init__(self, seed: int = 7, users: int = 8, documents: int = 30):
        rng = random.Random(seed)

        def new_id():
            return UUID(int=rng.getrandbits(128), version=4)

        self.users = [User(id=new_id(), email=f"person{i}-{seed}@matrix.example.com", hashed_password="unused")
                      for i in range(users)]
        self.organizations = [Organization(id=new_id(), name=f"Organization {i}") for i in range(2)]
        self.memberships = [
            OrganizationMembership(organization_id=o.id, user_id=u.id,
                                   role=rng.choice(("owner", "admin", "member", "auditor")))
            for o in self.organizations for u in self.users if rng.random() < 0.6
        ]
        self.groups = [Group(id=new_id(), organization_id=o.id, name=f"Group {i}")
                       for o in self.organizations for i in range(3)]
        # Includes people who left the organization and are still listed in its group.
        self.group_memberships = [GroupMembership(group_id=g.id, user_id=u.id)
                                  for g in self.groups for u in self.users if rng.random() < 0.4]
        self.documents = [
            Document(
                id=new_id(), user_id=rng.choice(self.users).id,
                organization_id=rng.choice([None, *(o.id for o in self.organizations)]),
                filename="m.txt", original_filename="m.txt", file_type="txt", file_size_bytes=1,
                storage_path=f"matrix/{i}", status=DocumentStatus.ready,
            )
            for i in range(documents)
        ]
        self.grants = []
        for document in self.documents:
            # Also on personal documents and to groups of the other organization, where they mean nothing.
            for permission in DOCUMENT_PERMISSIONS:
                if rng.random() < 0.3:
                    self.grants.append(DocumentPermission(
                        id=new_id(), document_id=document.id, permission=permission,
                        grantee_user_id=rng.choice(self.users).id))
                if rng.random() < 0.2:
                    self.grants.append(DocumentPermission(
                        id=new_id(), document_id=document.id, permission=permission,
                        grantee_group_id=rng.choice(self.groups).id))

    def layers(self) -> list[list]:
        """Rows in foreign key order."""
        return [self.users, self.organizations, self.memberships + self.groups,
                self.group_memberships + self.documents, self.grants]

    def allowed(self, user_id: UUID, permission: str) -> set[UUID]:
        organizations = {m.organization_id for m in self.memberships if m.user_id == user_id}
        groups = {m.group_id for m in self.group_memberships if m.user_id == user_id}
        organization_of = {g.id: g.organization_id for g in self.groups}
        result = set()
        for document in self.documents:
            if document.organization_id is None:
                if document.user_id == user_id:
                    result.add(document.id)
                continue
            if document.organization_id not in organizations:
                continue
            held = {
                g.permission for g in self.grants if g.document_id == document.id and (
                    g.grantee_user_id == user_id
                    or (g.grantee_group_id in groups and organization_of[g.grantee_group_id] == document.organization_id)
                )
            }
            if document.user_id == user_id:
                held = set(DOCUMENT_PERMISSIONS)
            if "manage" in held:
                held.add("query")
            if held:
                held.add("read")
            if permission in held:
                result.add(document.id)
        return result
