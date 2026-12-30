using DocuMind.BusinessApi.Data;
using DocuMind.BusinessApi.Http;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Authorization.Policy;

namespace DocuMind.BusinessApi.Security;

/// <summary>The caller must hold one of the roles in the organization named by the route.</summary>
public sealed record OrganizationRole(params string[] Roles) : IAuthorizationRequirement;

/// <summary>The caller must hold the permission on the document named by the route.</summary>
public sealed record DocumentPermission(string Permission) : IAuthorizationRequirement;

/// <summary>Why access was refused. Hidden resources are answered as missing.</summary>
public sealed class Refusal(IAuthorizationHandler handler, bool hidden, AuditEntry entry) : AuthorizationFailureReason(handler, "")
{
    public bool Hidden => hidden;
    public AuditEntry Entry => entry;
}

public static class Policies
{
    public const string Member = "organization-member";
    public const string Manager = "organization-manager";
    public const string AuditReader = "organization-audit-reader";

    public static string Document(string permission) => $"document-{permission}";

    public static void Add(AuthorizationOptions options)
    {
        var signedIn = new AuthorizationPolicyBuilder().RequireAuthenticatedUser().Build();
        options.DefaultPolicy = signedIn;
        options.FallbackPolicy = signedIn;
        Require(Member, new OrganizationRole("owner", "admin", "member", "auditor"));
        Require(Manager, new OrganizationRole("owner", "admin"));
        Require(AuditReader, new OrganizationRole("owner", "admin", "auditor"));
        foreach (var permission in new[] { "read", "query", "manage", "delete", "share" })
            Require(Document(permission), new DocumentPermission(permission));

        void Require(string name, IAuthorizationRequirement requirement) =>
            options.AddPolicy(name, policy => policy.RequireAuthenticatedUser().AddRequirements(requirement));
    }
}

public sealed class OrganizationRoleHandler(Database database) : AuthorizationHandler<OrganizationRole>
{
    protected override async Task HandleRequirementAsync(AuthorizationHandlerContext context, OrganizationRole requirement)
    {
        if (context.User.FindUserId() is not { } userId || context.Resource is not HttpContext http)
            return;
        var organizationId = Guid.Parse((string)http.GetRouteValue("organizationId")!);
        var role = await database.InTransaction(userId, session => session.RoleIn(organizationId), http.RequestAborted);
        if (role is not null && requirement.Roles.Contains(role))
            context.Succeed(requirement);
        else
            context.Fail(new Refusal(this, hidden: role is null, new AuditEntry("access.denied",
                role is null ? null : organizationId, "organization", organizationId, Outcome: "denied")));
    }
}

public sealed class DocumentPermissionHandler(Database database) : AuthorizationHandler<DocumentPermission>
{
    protected override async Task HandleRequirementAsync(AuthorizationHandlerContext context, DocumentPermission requirement)
    {
        if (context.User.FindUserId() is not { } userId || context.Resource is not HttpContext http)
            return;
        var documentId = Guid.Parse((string)http.GetRouteValue("documentId")!);
        var (allowed, readable, organizationId) = await database.InTransaction(userId, async session =>
        {
            if (await session.HasDocumentPermission(documentId, requirement.Permission))
                return (true, true, (Guid?)null);
            // The organization is needed for its audit log only; the caller is never told.
            return (false, await session.HasDocumentPermission(documentId, "read"),
                await session.Scalar<Guid?>("SELECT document_organization($1)", documentId));
        }, http.RequestAborted);
        if (allowed)
            context.Succeed(requirement);
        else
            context.Fail(new Refusal(this, hidden: !readable, new AuditEntry("access.denied", organizationId, "document",
                documentId, new { permission = requirement.Permission }, "denied")));
    }
}

public static class AccessQueries
{
    public static Task<string?> RoleIn(this DbSession session, Guid organizationId) => session.Scalar<string>(
        "SELECT role FROM organization_memberships WHERE organization_id = $1 AND user_id = $2", organizationId, session.UserId);

    /// <summary>The rules live in the SQL function that row-level security and FastAPI also use.</summary>
    public static Task<bool> HasDocumentPermission(this DbSession session, Guid documentId, string permission) =>
        session.Scalar<bool>("SELECT has_document_permission($1, $2, $3)", session.UserId, documentId, permission);
}

/// <summary>Turns a refusal into an audited 404 or 403. Everything else keeps the framework's behaviour.</summary>
public sealed class RefusalResponder : IAuthorizationMiddlewareResultHandler
{
    private readonly AuthorizationMiddlewareResultHandler _default = new();

    public Task HandleAsync(RequestDelegate next, HttpContext context, AuthorizationPolicy policy, PolicyAuthorizationResult result)
    {
        if (!result.Forbidden || result.AuthorizationFailure?.FailureReasons.OfType<Refusal>().FirstOrDefault() is not { } refusal)
            return _default.HandleAsync(next, context, policy, result);
        throw refusal.Hidden
            ? ApiException.NotFound(refusal.Entry.ResourceType == "document" ? "Document" : "Organization", refusal.Entry)
            : ApiException.Forbidden(StatusCodeErrors.Detail(403), refusal.Entry);
    }
}
