# syntax=docker/dockerfile:1
FROM --platform=$BUILDPLATFORM mcr.microsoft.com/dotnet/sdk:10.0.405-noble AS build
WORKDIR /source
COPY Directory.Build.props ./
COPY src/DocuMind.BusinessApi/DocuMind.BusinessApi.csproj src/DocuMind.BusinessApi/packages.lock.json src/DocuMind.BusinessApi/
RUN dotnet restore src/DocuMind.BusinessApi --locked-mode
COPY src/ src/
# Framework-dependent and portable, so one build serves both amd64 and arm64.
RUN dotnet publish src/DocuMind.BusinessApi --no-restore -c Release -o /app -p:UseAppHost=false

# Chiseled: no shell, no package manager, and a non-root default user.
FROM mcr.microsoft.com/dotnet/aspnet:10.0.16-noble-chiseled
WORKDIR /app
COPY --from=build /app ./
USER $APP_UID
ENV ASPNETCORE_HTTP_PORTS=8080 DOTNET_EnableDiagnostics=0
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=6 CMD ["dotnet", "DocuMind.BusinessApi.dll", "--healthcheck"]
ENTRYPOINT ["dotnet", "DocuMind.BusinessApi.dll"]
