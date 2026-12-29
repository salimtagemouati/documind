using System.ComponentModel.DataAnnotations;
using DocuMind.BusinessApi.Data;
using DocuMind.BusinessApi.Http;
using DocuMind.BusinessApi.Security;
using Microsoft.AspNetCore.Http.HttpResults;

namespace DocuMind.BusinessApi.Endpoints;

public sealed record GroupResponse(Guid Id, string Name, int MemberCount);
public sealed record CreateGroupRequest(
    [property: Required(ErrorMessage = "name is required"), StringLength(200, ErrorMessage = "name is too long")] string Name);
public sealed record GroupMemberResponse(Guid UserId, string Email, string? FullName);
public sealed record AddGroupMemberRequest([property: Required(ErrorMessage = "user_id is required")] Guid? UserId);

public static class GroupEndpoints
{
    public static void MapGroups(this IEndpointRouteBuilder api)
    {
        var groups = api.MapGroup("/organizations/{organizationId:guid}/groups").WithTags("Groups");
        groups.MapGet("", List).RequireAuthorization(Policies.Member).ProducesError(404);
        groups.MapPost("", Create).RequireAuthorization(Policies.Manager)
            .Validates<CreateGroupRequest>().ProducesError(403).ProducesError(404).ProducesError(409);
        groups.MapDelete("/{groupId:guid}", Delete).RequireAuthorization(Policies.Manager).ProducesError(403).ProducesError(404);

        groups.MapGet("/{groupId:guid}/members", ListMembers).RequireAuthorization(Policies.Member).ProducesError(404);
        groups.MapPost("/{groupId:guid}/members", AddMember).RequireAuthorization(Policies.Manager)
            .Validates<AddGroupMemberRequest>().ProducesError(403).ProducesError(404).ProducesError(409);
        groups.MapDelete("/{groupId:guid}/members/{userId:guid}", RemoveMember).RequireAuthorization(Policies.Manager)
            .ProducesError(403).ProducesError(404);
    }

    private static Task<List<GroupResponse>> List(Guid organizationId, HttpContext context, Database database,
        CancellationToken cancellation) =>
        database.InTransaction(context.UserId(), session => session.Query(
            """
            SELECT g.id, g.name, count(m.user_id)::int FROM groups g
            LEFT JOIN group_memberships m ON m.group_id = g.id
            WHERE g.organization_id = $1 GROUP BY g.id, g.name ORDER BY lower(g.name), g.id
            """,
            row => new GroupResponse(row.GetGuid(0), row.GetString(1), row.GetInt32(2)), organizationId), cancellation);

    private static async Task<Created<GroupResponse>> Create(Guid organizationId, CreateGroupRequest body, HttpContext context,
        Database database, CancellationToken cancellation)
    {
        var group = new GroupResponse(Guid.NewGuid(), body.Name.Trim(), 0);
        await database.InTransaction(context.UserId(), async session =>
        {
            await session.LockForManager(organizationId);
            var added = await session.Execute(
                "INSERT INTO groups (id, organization_id, name) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
                group.Id, organizationId, group.Name);
            if (added == 0)
                throw ApiException.Conflict("A group with this name already exists");
            await session.Record(context, new AuditEntry("group.create", organizationId, "group", group.Id));
        }, cancellation);
        return TypedResults.Created((string?)null, group);
    }

    /// <summary>The database also removes the group's memberships and its document grants.</summary>
    private static async Task<NoContent> Delete(Guid organizationId, Guid groupId, HttpContext context, Database database,
        CancellationToken cancellation)
    {
        await database.InTransaction(context.UserId(), async session =>
        {
            await session.LockForManager(organizationId);
            if (await session.Execute("DELETE FROM groups WHERE id = $1 AND organization_id = $2", groupId, organizationId) == 0)
                throw ApiException.NotFound("Group");
            await session.Record(context, new AuditEntry("group.delete", organizationId, "group", groupId));
        }, cancellation);
        return TypedResults.NoContent();
    }

    private static Task<List<GroupMemberResponse>> ListMembers(Guid organizationId, Guid groupId, HttpContext context,
        Database database, CancellationToken cancellation) =>
        database.InTransaction(context.UserId(), async session =>
        {
            await RequireGroup(session, organizationId, groupId);
            return await session.Query(
                """
                SELECT u.id, u.email::text, u.full_name::text FROM group_memberships m JOIN users u ON u.id = m.user_id
                WHERE m.group_id = $1 ORDER BY lower(u.email), u.id
                """,
                row => new GroupMemberResponse(row.GetGuid(0), row.GetString(1), row.Optional<string>(2)), groupId);
        }, cancellation);

    private static async Task<Created<GroupMemberResponse>> AddMember(Guid organizationId, Guid groupId, AddGroupMemberRequest body,
        HttpContext context, Database database, CancellationToken cancellation)
    {
        var userId = body.UserId!.Value;
        var added = await database.InTransaction(context.UserId(), async session =>
        {
            await session.LockForManager(organizationId);
            await RequireGroup(session, organizationId, groupId);
            var member = await session.FindMember(organizationId, userId)
                ?? throw ApiException.Invalid("This person is not a member of the organization");
            if (await session.Execute("INSERT INTO group_memberships (group_id, user_id) VALUES ($1, $2) ON CONFLICT DO NOTHING",
                    groupId, userId) == 0)
                throw ApiException.Conflict("This person is already in the group");
            await session.Record(context, new AuditEntry("group.member_add", organizationId, "group", groupId, new { user_id = userId }));
            return new GroupMemberResponse(member.UserId, member.Email, member.FullName);
        }, cancellation);
        return TypedResults.Created((string?)null, added);
    }

    private static async Task<NoContent> RemoveMember(Guid organizationId, Guid groupId, Guid userId, HttpContext context,
        Database database, CancellationToken cancellation)
    {
        await database.InTransaction(context.UserId(), async session =>
        {
            await session.LockForManager(organizationId);
            await RequireGroup(session, organizationId, groupId);
            if (await session.Execute("DELETE FROM group_memberships WHERE group_id = $1 AND user_id = $2", groupId, userId) == 0)
                throw ApiException.NotFound("Group member");
            await session.Record(context, new AuditEntry("group.member_remove", organizationId, "group", groupId, new { user_id = userId }));
        }, cancellation);
        return TypedResults.NoContent();
    }

    private static async Task RequireGroup(DbSession session, Guid organizationId, Guid groupId)
    {
        if (!await session.Scalar<bool>("SELECT EXISTS (SELECT 1 FROM groups WHERE id = $1 AND organization_id = $2)",
                groupId, organizationId))
            throw ApiException.NotFound("Group");
    }
}
