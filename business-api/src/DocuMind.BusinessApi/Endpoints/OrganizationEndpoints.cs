using System.ComponentModel.DataAnnotations;
using DocuMind.BusinessApi.Data;
using DocuMind.BusinessApi.Http;
using DocuMind.BusinessApi.Security;
using Microsoft.AspNetCore.Http.HttpResults;

namespace DocuMind.BusinessApi.Endpoints;

public sealed record OrganizationResponse(Guid Id, string Name, string Role);
public sealed record CreateOrganizationRequest(
    [property: Required(ErrorMessage = "name is required"), StringLength(200, ErrorMessage = "name is too long")] string Name);

public sealed record MemberResponse(Guid UserId, string Email, string? FullName, string Role);
public sealed record AddMemberRequest(
    [property: Required(ErrorMessage = "email is required"), StringLength(320, ErrorMessage = "email is too long")] string Email,
    [property: Required(ErrorMessage = "role is required"), AllowedRole] string Role);
public sealed record ChangeRoleRequest([property: Required(ErrorMessage = "role is required"), AllowedRole] string Role);

public sealed class AllowedRoleAttribute() : AllowedValuesAttribute("owner", "admin", "member", "auditor")
{
    public override string FormatErrorMessage(string name) => "role must be owner, admin, member or auditor";
}

public static class OrganizationEndpoints
{
    public static void MapOrganizations(this IEndpointRouteBuilder api)
    {
        var organizations = api.MapGroup("/organizations").WithTags("Organizations");
        organizations.MapGet("", List);
        organizations.MapPost("", Create).Validates<CreateOrganizationRequest>();

        var members = organizations.MapGroup("/{organizationId:guid}/members").WithTags("Members");
        members.MapGet("", ListMembers).RequireAuthorization(Policies.Member).ProducesError(404);
        members.MapPost("", AddMember).RequireAuthorization(Policies.Manager)
            .Validates<AddMemberRequest>().ProducesError(403).ProducesError(404).ProducesError(409);
        members.MapPatch("/{userId:guid}", ChangeRole).RequireAuthorization(Policies.Manager)
            .Validates<ChangeRoleRequest>().ProducesError(403).ProducesError(404).ProducesError(409);
        members.MapDelete("/{userId:guid}", RemoveMember).RequireAuthorization(Policies.Manager)
            .ProducesError(403).ProducesError(404).ProducesError(409);
    }

    private static Task<List<OrganizationResponse>> List(HttpContext context, Database database, CancellationToken cancellation) =>
        database.InTransaction(context.UserId(), session => session.Query(
            """
            SELECT o.id, o.name, m.role FROM organization_memberships m
            JOIN organizations o ON o.id = m.organization_id
            WHERE m.user_id = $1 ORDER BY lower(o.name), o.id
            """,
            row => new OrganizationResponse(row.GetGuid(0), row.GetString(1), row.GetString(2)), context.UserId()), cancellation);

    private static async Task<Created<OrganizationResponse>> Create(CreateOrganizationRequest body, HttpContext context,
        Database database, CancellationToken cancellation)
    {
        var organization = new OrganizationResponse(Guid.NewGuid(), body.Name.Trim(), "owner");
        await database.InTransaction(context.UserId(), async session =>
        {
            await session.Execute("INSERT INTO organizations (id, name) VALUES ($1, $2)", organization.Id, organization.Name);
            await session.Execute(
                "INSERT INTO organization_memberships (organization_id, user_id, role) VALUES ($1, $2, 'owner')",
                organization.Id, session.UserId);
            await session.Record(context, new AuditEntry("organization.create", organization.Id, "organization", organization.Id));
        }, cancellation);
        return TypedResults.Created((string?)null, organization);
    }

    private static Task<List<MemberResponse>> ListMembers(Guid organizationId, HttpContext context, Database database,
        CancellationToken cancellation) =>
        database.InTransaction(context.UserId(), session => session.Query(
            """
            SELECT u.id, u.email::text, u.full_name::text, m.role FROM organization_memberships m
            JOIN users u ON u.id = m.user_id
            WHERE m.organization_id = $1 ORDER BY lower(u.email), u.id
            """,
            row => new MemberResponse(row.GetGuid(0), row.GetString(1), row.Optional<string>(2), row.GetString(3)),
            organizationId), cancellation);

    private static async Task<Created<MemberResponse>> AddMember(Guid organizationId, AddMemberRequest body, HttpContext context,
        Database database, CancellationToken cancellation)
    {
        var member = await database.InTransaction(context.UserId(), async session =>
        {
            var actorRole = await session.LockForManager(organizationId);
            if (body.Role == "owner" && actorRole != "owner")
                throw OwnersOnly(organizationId);
            var userId = await session.FindAccount(body.Email.Trim())
                ?? throw ApiException.Invalid("No active account uses this email address");
            var added = await session.Execute(
                """
                INSERT INTO organization_memberships (organization_id, user_id, role) VALUES ($1, $2, $3)
                ON CONFLICT DO NOTHING
                """, organizationId, userId, body.Role);
            if (added == 0)
                throw ApiException.Conflict("This person is already a member");
            await session.Record(context, new AuditEntry("member.add", organizationId, "user", userId, new { role = body.Role }));
            // Only now is the account a colleague whose profile the caller may see.
            return (await session.FindMember(organizationId, userId))!;
        }, cancellation);
        return TypedResults.Created((string?)null, member);
    }

    private static Task<MemberResponse> ChangeRole(Guid organizationId, Guid userId, ChangeRoleRequest body, HttpContext context,
        Database database, CancellationToken cancellation) =>
        database.InTransaction(context.UserId(), async session =>
        {
            var actorRole = await session.LockForManager(organizationId);
            var member = await session.FindMember(organizationId, userId) ?? throw ApiException.NotFound("Member");
            if ((member.Role == "owner" || body.Role == "owner") && actorRole != "owner")
                throw OwnersOnly(organizationId);
            if (member.Role == body.Role)
                return member;
            if (member.Role == "owner")
                await session.RequireAnotherOwner(organizationId, userId);
            // Recorded first: after stepping down, the caller may no longer be allowed to.
            await session.Record(context, new AuditEntry("member.update", organizationId, "user", userId,
                new { from = member.Role, to = body.Role }));
            await session.Execute(
                "UPDATE organization_memberships SET role = $3 WHERE organization_id = $1 AND user_id = $2",
                organizationId, userId, body.Role);
            return member with { Role = body.Role };
        }, cancellation);

    /// <summary>
    /// Also removes the member's group memberships and direct grants here, so that adding the person
    /// again later does not bring old access back. Documents they uploaded stay in the organization.
    /// </summary>
    private static async Task<NoContent> RemoveMember(Guid organizationId, Guid userId, HttpContext context, Database database,
        CancellationToken cancellation)
    {
        await database.InTransaction(context.UserId(), async session =>
        {
            var actorRole = await session.LockForManager(organizationId);
            var member = await session.FindMember(organizationId, userId) ?? throw ApiException.NotFound("Member");
            if (member.Role == "owner")
            {
                if (actorRole != "owner")
                    throw OwnersOnly(organizationId);
                await session.RequireAnotherOwner(organizationId, userId);
            }
            var groups = await session.Execute(
                """
                DELETE FROM group_memberships WHERE user_id = $2
                AND group_id IN (SELECT id FROM groups WHERE organization_id = $1)
                """, organizationId, userId);
            var grants = await session.RevokeDirectGrants(organizationId, userId);
            // Recorded before the membership goes, for a caller who removes themselves.
            await session.Record(context, new AuditEntry("member.remove", organizationId, "user", userId,
                new { role = member.Role, groups_left = groups, grants_revoked = grants }));
            await session.Execute(
                "DELETE FROM organization_memberships WHERE organization_id = $1 AND user_id = $2", organizationId, userId);
        }, cancellation);
        return TypedResults.NoContent();
    }

    private static ApiException OwnersOnly(Guid organizationId) => ApiException.Forbidden("Only an owner can change owners",
        new AuditEntry("access.denied", organizationId, "organization", organizationId, Outcome: "denied"));
}
