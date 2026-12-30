using System.ComponentModel.DataAnnotations;

namespace DocuMind.BusinessApi.Http;

public static class RequestValidation
{
    /// <summary>Checks the DataAnnotations on the request record and answers 422, as FastAPI does.</summary>
    public static RouteHandlerBuilder Validates<T>(this RouteHandlerBuilder builder) where T : class =>
        builder.AddEndpointFilter(async (context, next) =>
        {
            var body = context.Arguments.OfType<T>().First();
            var problems = new List<ValidationResult>();
            if (!Validator.TryValidateObject(body, new ValidationContext(body), problems, validateAllProperties: true))
                throw ApiException.Invalid(problems[0].ErrorMessage ?? "Invalid request");
            return await next(context);
        }).ProducesError(400).ProducesError(422);

    public static RouteHandlerBuilder ProducesError(this RouteHandlerBuilder builder, int status) =>
        builder.Produces<ErrorResponse>(status);
}
