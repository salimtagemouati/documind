using System.ComponentModel.DataAnnotations;
using DocuMind.BusinessApi.Data;
using DocuMind.BusinessApi.Http;
using DocuMind.BusinessApi.Security;
using Microsoft.AspNetCore.Http.HttpResults;

namespace DocuMind.BusinessApi.Endpoints;

public sealed record DocumentOwner(Guid UserId, string Email);
public sealed record GrantResponse(Guid Id, string GranteeType, Guid GranteeId, string GranteeName, string Permission, DateTimeOffset CreatedAt);
public sealed record DocumentAccessResponse(bool CanShare, DocumentOwner Owner, IReadOnlyList<GrantResponse> Grants);

public sealed record GrantRequest(
    [property: Required(ErrorMessage = "grantee_type is required"),
               AllowedValues("user", "group", ErrorMessage = "grantee_type must be user or group")] string GranteeType,
    [property: Required(ErrorMessage = "grantee_id is required")] Guid? GranteeId,
    [property: Required(ErrorMessage = "permissions is required"), DocumentPermissionList] string[] Permissions);

public sealed class DocumentPermissionListAttribute : ValidationAttribute
{
    private static readonly string[] Known = ["read", "query", "manage", "delete", "share"];

    public DocumentPermissionListAttribute() : base("permissions must list read, query, manage, delete or share") { }

    public override bool IsValid(object? value) => value is null || value is string[] { Length: > 0 } names && names.All(Known.Contains);
}

public static class DocumentPermissionEndpoints
{
    public static void MapDocumentPermissions(this IEndpointRouteBuilder api)
    {
        var permissions = api.MapGroup("/documents/{documentId:guid}/permissions").WithTags("Document permissions")
            .RequireAuthorization(Policies.Document("share"));
        permissions.MapGet("", Get).ProducesError(403).ProducesError(404);
        permissions.MapPost("", Grant).Validates<GrantRequest>().ProducesError(403).ProducesError(404).ProducesError(409);
        permissions.MapDelete("/{grantId:guid}", Revoke).ProducesError(403).ProducesError(404);
    }

    private static Task<DocumentAccessResponse> Get(Guid documentId, HttpContext context, Database database,
        CancellationToken cancellation) =>
        database.InTransaction(context.UserId(), session => ReadAccess(session, documentId), cancellation);

    private static async Task<Created<DocumentAccessResponse>> Grant(Guid documentId, GrantRequest body, HttpContext context,
        Database database, CancellationToken cancellation)
    {
        var (isUser, granteeId) = (body.GranteeType == "user", body.GranteeId!.Value);
        var access = await database.InTransaction(context.UserId(), async session =>
        {
            var (organizationId, ownerId) = await LockDocument(session, documentId);
            if (organizationId is null)
                throw ApiException.Invalid("Personal documents cannot be shared");
            var belongs = await session.Scalar<bool>(isUser
                ? "SELECT EXISTS (SELECT 1 FROM organization_memberships WHERE organization_id = $1 AND user_id = $2)"
                : "SELECT EXISTS (SELECT 1 FROM groups WHERE organization_id = $1 AND id = $2)", organizationId, granteeId);
            if (!belongs)
                throw ApiException.Invalid("The grantee does not belong to the document's organization");

            var added = new List<string>();
            foreach (var permission in body.Permissions.Distinct())
            {
                if (ownerId != session.UserId && !await session.HasDocumentPermission(documentId, permission))
                    throw ApiException.Forbidden("You cannot grant a permission you do not hold",
                        Denied(organizationId, documentId, permission));
                if (await session.Execute(
                        $"""
                        INSERT INTO document_permissions (id, document_id, {(isUser ? "grantee_user_id" : "grantee_group_id")}, permission, granted_by)
                        VALUES ($1, $2, $3, $4, $5) ON CONFLICT DO NOTHING
                        """, Guid.NewGuid(), documentId, granteeId, permission, session.UserId) > 0)
                    added.Add(permission);
            }
            if (added.Count > 0)
                await session.Record(context, new AuditEntry("permission.grant", organizationId, "document", documentId,
                    new { grantee_type = body.GranteeType, grantee_id = granteeId, permissions = added }));
            return await ReadAccess(session, documentId);
        }, cancellation);
        return TypedResults.Created((string?)null, access);
    }

    private static async Task<NoContent> Revoke(Guid documentId, Guid grantId, HttpContext context, Database database,
        CancellationToken cancellation)
    {
        await database.InTransaction(context.UserId(), async session =>
        {
            var (organizationId, _) = await LockDocument(session, documentId);
            var grant = (await ReadGrants(session, documentId)).SingleOrDefault(row => row.Id == grantId)
                ?? throw ApiException.NotFound("Grant");
            // Recorded first: revoking one's own `share` ends the right to act on this document.
            await session.Record(context, new AuditEntry("permission.revoke", organizationId, "document", documentId,
                new { grantee_type = grant.GranteeType, grantee_id = grant.GranteeId, permission = grant.Permission }));
            if (await session.Execute("DELETE FROM document_permissions WHERE id = $1 AND document_id = $2", grantId, documentId) == 0)
                throw ApiException.NotFound("Grant");
        }, cancellation);
        return TypedResults.NoContent();
    }

    /// <summary>Takes the organization's lock, then checks `share` again, since it may have changed since the policy ran.</summary>
    private static async Task<(Guid? OrganizationId, Guid OwnerId)> LockDocument(DbSession session, Guid documentId)
    {
        // The organization of a document never changes, so it can be read before the lock.
        var rows = await session.Query("SELECT organization_id, user_id FROM documents WHERE id = $1",
            row => (row.Optional<Guid?>(0), row.GetGuid(1)), documentId);
        if (rows is not [var (organizationId, ownerId)])
            throw ApiException.NotFound("Document");
        if (organizationId is { } id)
            await session.LockOrganization(id);
        if (!await session.HasDocumentPermission(documentId, "read"))
            throw ApiException.NotFound("Document");
        if (!await session.HasDocumentPermission(documentId, "share"))
            throw ApiException.Forbidden(StatusCodeErrors.Detail(403), Denied(organizationId, documentId, "share"));
        return (organizationId, ownerId);
    }

    private static async Task<DocumentAccessResponse> ReadAccess(DbSession session, Guid documentId)
    {
        var documents = await session.Query(
            """
            SELECT d.organization_id IS NOT NULL, d.user_id, u.email::text
            FROM documents d JOIN users u ON u.id = d.user_id WHERE d.id = $1
            """,
            row => (CanShare: row.GetBoolean(0), Owner: new DocumentOwner(row.GetGuid(1), row.GetString(2))), documentId);
        if (documents is not [var document])
            throw ApiException.NotFound("Document");
        return new DocumentAccessResponse(document.CanShare, document.Owner, await ReadGrants(session, documentId));
    }

    private static Task<List<GrantResponse>> ReadGrants(DbSession session, Guid documentId) => session.Query(
        """
        SELECT p.id, p.grantee_user_id IS NOT NULL, coalesce(p.grantee_user_id, p.grantee_group_id),
               coalesce(g.name, nullif(u.full_name, ''), u.email)::text, p.permission, p.created_at
        FROM document_permissions p
        LEFT JOIN users u ON u.id = p.grantee_user_id
        LEFT JOIN groups g ON g.id = p.grantee_group_id
        WHERE p.document_id = $1 ORDER BY p.created_at, p.id
        """,
        row => new GrantResponse(row.GetGuid(0), row.GetBoolean(1) ? "user" : "group", row.GetGuid(2), row.GetString(3),
            row.GetString(4), row.GetFieldValue<DateTimeOffset>(5)), documentId);

    private static AuditEntry Denied(Guid? organizationId, Guid documentId, string permission) =>
        new("access.denied", organizationId, "document", documentId, new { permission }, "denied");
}
