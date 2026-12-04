<#
.SYNOPSIS
  Despliega la API simulada (SIAC, DOGV, Liferay) en Azure Container Apps.

.DESCRIPTION
  Compila la imagen en Azure Container Registry (sin Docker local), crea un entorno
  de Container Apps y la app con una API key guardada como secreto.
  Requiere Azure CLI con sesión iniciada (az login) y la extensión containerapp.

.EXAMPLE
  ./scripts/deploy-api.ps1 -ResourceGroup rg-agente-consulta-demo -Location swedencentral
#>
param(
    [string]$ResourceGroup = "rg-agente-consulta-demo",
    [string]$Location = "swedencentral",
    [string]$AppName = "mock-api",
    [string]$EnvName = "mock-env",
    [string]$ImageTag = "v1"
)
$ErrorActionPreference = "Stop"
$apiDir = Join-Path $PSScriptRoot "..\api"

az extension add -n containerapp --upgrade -y | Out-Null
foreach ($p in "Microsoft.App", "Microsoft.ContainerRegistry", "Microsoft.OperationalInsights") {
    az provider register -n $p --wait | Out-Null
}

az group create -n $ResourceGroup -l $Location -o none

$acr = az acr list -g $ResourceGroup --query "[0].name" -o tsv
if (-not $acr) {
    $acr = ("mockapi" + (Get-Random -Maximum 99999)).ToLower()
    az acr create -n $acr -g $ResourceGroup -l $Location --sku Basic -o none
}

# --no-logs avoids a console-encoding crash of the log streamer on Windows.
az acr build -r $acr -t "$AppName`:$ImageTag" --no-logs $apiDir -o none
do {
    Start-Sleep 10
    $status = az acr task list-runs -r $acr --top 1 --query "[0].status" -o tsv
} while ($status -in "Queued", "Running")
if ($status -ne "Succeeded") { throw "La compilación de la imagen terminó en estado $status" }

if (-not (az containerapp env show -n $EnvName -g $ResourceGroup --query name -o tsv 2>$null)) {
    az containerapp env create -n $EnvName -g $ResourceGroup -l $Location --logs-destination none -o none
}

$apiKey = -join ((48..57) + (97..122) | Get-Random -Count 32 | ForEach-Object { [char]$_ })

az containerapp create -n $AppName -g $ResourceGroup --environment $EnvName `
    --image "$acr.azurecr.io/$AppName`:$ImageTag" `
    --registry-server "$acr.azurecr.io" --registry-identity system `
    --ingress external --target-port 8000 --min-replicas 1 --max-replicas 1 `
    --secrets "api-key=$apiKey" --env-vars "API_KEY=secretref:api-key" -o none

$fqdn = az containerapp show -n $AppName -g $ResourceGroup --query properties.configuration.ingress.fqdn -o tsv
Write-Host "API desplegada en: https://$fqdn"
Write-Host "API key (guárdala en un lugar seguro, no la subas al repositorio): $apiKey"
Write-Host "Recupérala más tarde con: az containerapp secret show -n $AppName -g $ResourceGroup --secret-name api-key"
