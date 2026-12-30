using DocuMind.BusinessApi.Data;
using DocuMind.BusinessApi.Http;
using DocuMind.BusinessApi.Security;

namespace DocuMind.BusinessApi.Endpoints;

public static class OrganizationQueries
{
    /// <summary>
    /// Serializes every change to one organization's people, groups and grants until the transaction
    /// ends. The statements after it see what the previous holder committed, which is what makes the
    /// last-owner rule and "the grantee is a member" hold under concurrent requests.
    /// </summary>
    public static Task LockOrganization(this DbSession session, Guid organizationId) =>
        session.Execute("SELECT pg_advisory_xact_lock(hashtextextended('documind.organization.' || $1, 0))", organizationId.ToString());

    /// <summary>Checks the caller's role again under the lock; it may have changed since the policy ran.</summary>
    public static async Task<string> LockForManager(this DbSession session, Guid organizationId)
    {
        await session.LockOrganization(organizationId);
        return await session.RoleIn(organizationId) switch
        {
            null => throw ApiException.NotFound("Organization"),
            "owner" => "owner",
            "admin" => "admin",
            _ => throw ApiException.Forbidden(StatusCodeErrors.Detail(403),
                new AuditEntry("access.denied", organizationId, "organization", organizationId, Outcome: "denied")),
        };
    }

    public static async Task<MemberResponse?> FindMember(this DbSession session, Guid organizationId, Guid userId) =>
        (await session.Query(
            """
            SELECT u.id, u.email::text, u.full_name::text, m.role FROM organization_memberships m
            JOIN users u ON u.id = m.user_id WHERE m.organization_id = $1 AND m.user_id = $2
            """,
            row => new MemberResponse(row.GetGuid(0), row.GetString(1), row.Optional<string>(2), row.GetString(3)),
            organizationId, userId)).SingleOrDefault();

    /// <summary>A deactivated owner cannot act, so only active ones count.</summary>
    public static async Task RequireAnotherOwner(this DbSession session, Guid organizationId, Guid leaving)
    {
        var another = await session.Scalar<bool>(
            """
            SELECT EXISTS (SELECT 1 FROM organization_memberships m JOIN users u ON u.id = m.user_id
                           WHERE m.organization_id = $1 AND m.role = 'owner' AND m.user_id <> $2 AND u.is_active)
            """, organizationId, leaving);
        if (!another)
            throw ApiException.Conflict("An organization needs at least one active owner");
    }

    public static Task<Guid?> FindAccount(this DbSession session, string email) =>
        session.Scalar<Guid?>("SELECT id FROM users WHERE email = $1 AND is_active", email);

    /// <summary>A database function, because a manager may not see the documents these grants belong to.</summary>
    public static Task<int> RevokeDirectGrants(this DbSession session, Guid organizationId, Guid userId) =>
        session.Scalar<int>("SELECT revoke_member_grants($1, $2)", organizationId, userId);
}
