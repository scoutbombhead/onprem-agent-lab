<#
.SYNOPSIS
    Manage the onprem-agent-lab dev VM on AWS EC2 (free plan).

.DESCRIPTION
    plan     Show what 'up' would create and check permissions with an EC2 dry run. Changes nothing.
    up       Import the SSH key, create an SSH-only security group, launch the instance with
             infra/dev-vm/cloud-init.yaml as user data, and write the 'onprem-dev' entry in ~/.ssh/config.
    start    Start the stopped instance and update the IP in ~/.ssh/config (it changes on every start).
    stop     Stop the instance. Compute billing stops; the disk is kept.
    status   Show state, type, IP and launch time.
    destroy  Terminate the instance and delete its security group, key pair and SSH config entry.

    Uses the AWS CLI profile 'onprem-dev' (IAM user, short-lived credentials from 'aws login').
    Guide: docs/dev-vm.md. Works in Windows PowerShell 5.1 and PowerShell 7.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File infra\dev-vm\aws.ps1 plan
#>
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet("plan", "up", "start", "stop", "status", "destroy")]
    [string]$Command,
    [switch]$Force
)

$ErrorActionPreference = "Stop"

# --- Settings ---------------------------------------------------------------
$AwsProfile   = "onprem-dev"
$Region       = "eu-central-1"
$Name         = "onprem-dev"
$InstanceType = "m7i-flex.large"
$DiskGB       = 30
$KeyName      = "onprem-dev"
$SgName       = "onprem-dev-ssh"
$PublicKey    = Join-Path $HOME ".ssh\onprem_dev_ed25519.pub"
$SshConfig    = Join-Path $HOME ".ssh\config"
$UserData     = Join-Path $PSScriptRoot "cloud-init.yaml"
$AmiParameter = "/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id"
$Tags         = "{Key=Name,Value=$Name},{Key=project,Value=onprem-agent-lab}"

# --- Helpers ----------------------------------------------------------------
$AwsExe = (Get-Command aws -ErrorAction SilentlyContinue).Source
if (-not $AwsExe) { $AwsExe = "C:\Program Files\Amazon\AWSCLIV2\aws.exe" }
if (-not (Test-Path $AwsExe)) { throw "AWS CLI not found. Install it first (docs/dev-vm.md)." }

function Invoke-Aws {
    # Run an AWS CLI command with this project's profile and region; text output.
    $out = & $AwsExe @args --profile $AwsProfile --region $Region --output text
    if ($LASTEXITCODE -ne 0) { throw "aws $($args -join ' ') failed (exit code $LASTEXITCODE)" }
    if ($out -eq "None") { return $null }
    return $out
}

function Assert-LoggedIn {
    $arn = & $AwsExe sts get-caller-identity --profile $AwsProfile --query Arn --output text
    if ($LASTEXITCODE -ne 0 -or -not $arn) {
        throw "Not logged in. Run: aws login --remote --profile $AwsProfile (private window, IAM user)."
    }
    if ($arn -notmatch ":user/$AwsProfile$") {
        throw "Profile '$AwsProfile' is logged in as $arn, not the IAM user. Run 'aws logout --profile $AwsProfile' and log in again."
    }
}

function Get-InstanceId {
    $id = Invoke-Aws ec2 describe-instances `
        --filters "Name=tag:Name,Values=$Name" "Name=instance-state-name,Values=pending,running,stopping,stopped" `
        --query "Reservations[0].Instances[0].InstanceId"
    return $id
}

function Get-DefaultVpcId {
    $vpc = Invoke-Aws ec2 describe-vpcs --filters "Name=is-default,Values=true" --query "Vpcs[0].VpcId"
    if (-not $vpc) { throw "No default VPC in $Region. Create one in the VPC console (Actions > Create default VPC)." }
    return $vpc
}

function Get-SecurityGroupId([string]$VpcId) {
    return Invoke-Aws ec2 describe-security-groups `
        --filters "Name=group-name,Values=$SgName" "Name=vpc-id,Values=$VpcId" `
        --query "SecurityGroups[0].GroupId"
}

function Test-KeyPair {
    $k = Invoke-Aws ec2 describe-key-pairs --filters "Name=key-name,Values=$KeyName" --query "KeyPairs[0].KeyName"
    return [bool]$k
}

function Write-Utf8NoBom([string]$Path, [string]$Text) {
    # OpenSSH on Windows rejects a config file that starts with a byte-order mark.
    [System.IO.File]::WriteAllText($Path, $Text, (New-Object System.Text.UTF8Encoding($false)))
}

$BlockStart = "# >>> $Name (managed by infra/dev-vm/aws.ps1)"
$BlockEnd   = "# <<< $Name"
$BlockRegex = "(?s)" + [regex]::Escape($BlockStart) + ".*?" + [regex]::Escape($BlockEnd) + "\r?\n?"

function Set-SshConfig([string]$Ip) {
    $identity = "~/.ssh/" + [System.IO.Path]::GetFileNameWithoutExtension($PublicKey)
    $block = @(
        $BlockStart,
        "Host $Name",
        "    HostName $Ip",
        "    User dev",
        "    IdentityFile $identity",
        "    IdentitiesOnly yes",
        "    # Host key stored under the alias, so a new IP after restart is not a new host.",
        "    HostKeyAlias $Name",
        "    ServerAliveInterval 60",
        "    # Tunnels to services on the VM (open http://localhost:<port> on the laptop)",
        "    LocalForward 8069 localhost:8069",
        $BlockEnd
    ) -join "`n"
    $text = ""
    if (Test-Path $SshConfig) { $text = [System.IO.File]::ReadAllText($SshConfig) }
    if ($text -match $BlockRegex) {
        $text = [regex]::Replace($text, $BlockRegex, $block + "`n")
    } else {
        if ($text.Length -gt 0 -and -not $text.EndsWith("`n")) { $text += "`n" }
        $text += $block + "`n"
    }
    New-Item -ItemType Directory -Force (Split-Path $SshConfig) | Out-Null
    Write-Utf8NoBom $SshConfig $text
    Write-Host "SSH config: 'ssh $Name' now points to $Ip"
}

function Remove-SshConfig {
    if (-not (Test-Path $SshConfig)) { return }
    $text = [System.IO.File]::ReadAllText($SshConfig)
    if ($text -match $BlockRegex) {
        Write-Utf8NoBom $SshConfig ([regex]::Replace($text, $BlockRegex, ""))
        Write-Host "SSH config: removed '$Name' entry"
    }
}

function Get-PublicIp([string]$Id) {
    return Invoke-Aws ec2 describe-instances --instance-ids $Id --query "Reservations[0].Instances[0].PublicIpAddress"
}

# --- Commands ---------------------------------------------------------------
function Invoke-Plan {
    Assert-LoggedIn
    $vpc = Get-DefaultVpcId
    $ami = Invoke-Aws ssm get-parameter --name $AmiParameter --query "Parameter.Value"
    $amiName = Invoke-Aws ec2 describe-images --image-ids $ami --query "Images[0].Name"
    $existing = Get-InstanceId
    Write-Host ""
    Write-Host "'up' would use or create, in $Region (default VPC $vpc):"
    Write-Host ("  key pair        {0,-16} {1}" -f $KeyName, $(if (Test-KeyPair) { "exists" } else { "import from $PublicKey" }))
    Write-Host ("  security group  {0,-16} {1}" -f $SgName, $(if (Get-SecurityGroupId $vpc) { "exists" } else { "create: inbound TCP 22 only" }))
    Write-Host ("  instance        {0,-16} {1}" -f $Name, $(if ($existing) { "exists ($existing)" } else { "launch $InstanceType, $DiskGB GB gp3, IMDSv2 required" }))
    Write-Host ("  image           {0}" -f $amiName)
    Write-Host ("  user data       {0}" -f $UserData)
    Write-Host ("  ssh config      {0} (entry '{1}')" -f $SshConfig, $Name)
    if (-not (Test-Path $PublicKey)) {
        Write-Host ""
        Write-Host "Missing SSH key $PublicKey. Create it first (docs/dev-vm.md, step 1)." -ForegroundColor Yellow
    }

    # Dry run: checks permissions and that the instance type is allowed, launches nothing.
    $ErrorActionPreference = "Continue"
    $dry = & $AwsExe ec2 run-instances --dry-run --image-id $ami --instance-type $InstanceType `
        --profile $AwsProfile --region $Region 2>&1 | Out-String
    $ErrorActionPreference = "Stop"
    Write-Host ""
    if ($dry -match "DryRunOperation") {
        Write-Host "Dry run: OK. This user may launch $InstanceType here; nothing was created."
    } else {
        Write-Host "Dry run FAILED:" -ForegroundColor Red
        Write-Host $dry.Trim()
    }
}

function Invoke-Up {
    Assert-LoggedIn
    if (-not (Test-Path $PublicKey)) { throw "Missing SSH key $PublicKey. Create it first (docs/dev-vm.md, step 1)." }
    if (-not (Test-Path $UserData)) { throw "Missing $UserData" }

    $existing = Get-InstanceId
    if ($existing) { throw "Instance $existing already exists. Use 'start', 'status' or 'destroy'." }

    if (-not (Test-KeyPair)) {
        $keyUri = "fileb://" + ($PublicKey -replace "\\", "/")
        Invoke-Aws ec2 import-key-pair --key-name $KeyName --public-key-material $keyUri `
            --tag-specifications "ResourceType=key-pair,Tags=[$Tags]" | Out-Null
        Write-Host "Imported key pair $KeyName"
    }

    $vpc = Get-DefaultVpcId
    $sg = Get-SecurityGroupId $vpc
    if (-not $sg) {
        $sg = Invoke-Aws ec2 create-security-group --group-name $SgName `
            --description "onprem-agent-lab dev VM: SSH only" --vpc-id $vpc `
            --tag-specifications "ResourceType=security-group,Tags=[$Tags]" --query GroupId
        Invoke-Aws ec2 authorize-security-group-ingress --group-id $sg `
            --ip-permissions "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=0.0.0.0/0,Description=SSH}]" | Out-Null
        Write-Host "Created security group $SgName ($sg): inbound TCP 22 only"
    }

    $ami = Invoke-Aws ssm get-parameter --name $AmiParameter --query "Parameter.Value"
    $rootDevice = Invoke-Aws ec2 describe-images --image-ids $ami --query "Images[0].RootDeviceName"
    $userDataUri = "file://" + ($UserData -replace "\\", "/")

    $id = Invoke-Aws ec2 run-instances --image-id $ami --instance-type $InstanceType `
        --key-name $KeyName --security-group-ids $sg --user-data $userDataUri `
        --block-device-mappings "DeviceName=$rootDevice,Ebs={VolumeSize=$DiskGB,VolumeType=gp3,DeleteOnTermination=true}" `
        --metadata-options "HttpTokens=required,HttpEndpoint=enabled" `
        --tag-specifications "ResourceType=instance,Tags=[$Tags]" "ResourceType=volume,Tags=[$Tags]" `
        --query "Instances[0].InstanceId"
    Write-Host "Launched $id ($InstanceType). Waiting until it is running..."
    Invoke-Aws ec2 wait instance-running --instance-ids $id | Out-Null
    Set-SshConfig (Get-PublicIp $id)
    Write-Host ""
    Write-Host "Running. cloud-init needs 3-5 more minutes to install everything; then: ssh $Name"
    Write-Host "Stop it after each session: powershell -ExecutionPolicy Bypass -File infra\dev-vm\aws.ps1 stop"
}

function Invoke-Start {
    Assert-LoggedIn
    $id = Get-InstanceId
    if (-not $id) { throw "No instance named $Name. Use 'up' first." }
    Invoke-Aws ec2 start-instances --instance-ids $id | Out-Null
    Write-Host "Starting $id..."
    Invoke-Aws ec2 wait instance-running --instance-ids $id | Out-Null
    Set-SshConfig (Get-PublicIp $id)
}

function Invoke-Stop {
    Assert-LoggedIn
    $id = Get-InstanceId
    if (-not $id) { Write-Host "No instance named $Name."; return }
    Invoke-Aws ec2 stop-instances --instance-ids $id | Out-Null
    Write-Host "Stopping $id..."
    Invoke-Aws ec2 wait instance-stopped --instance-ids $id | Out-Null
    Write-Host "Stopped. Compute billing has stopped; the disk is kept."
}

function Invoke-Status {
    Assert-LoggedIn
    $id = Get-InstanceId
    if (-not $id) { Write-Host "No instance named $Name in $Region."; return }
    $info = Invoke-Aws ec2 describe-instances --instance-ids $id `
        --query "Reservations[0].Instances[0].[InstanceId,State.Name,InstanceType,PublicIpAddress,LaunchTime]"
    $f = ($info -join "`t") -split "`t"
    Write-Host ("instance  {0}`nstate     {1}`ntype      {2}`nip        {3}`nlaunched  {4}" -f $f[0], $f[1], $f[2], $f[3], $f[4])
}

function Invoke-Destroy {
    Assert-LoggedIn
    $id = Get-InstanceId
    if (-not $Force) {
        $answer = Read-Host "Terminate '$Name' ($id) and delete its disk, security group and key pair? Type 'yes'"
        if ($answer -ne "yes") { Write-Host "Cancelled."; return }
    }
    if ($id) {
        Invoke-Aws ec2 terminate-instances --instance-ids $id | Out-Null
        Write-Host "Terminating $id..."
        Invoke-Aws ec2 wait instance-terminated --instance-ids $id | Out-Null
    }
    $vpc = Get-DefaultVpcId
    $sg = Get-SecurityGroupId $vpc
    if ($sg) { Invoke-Aws ec2 delete-security-group --group-id $sg | Out-Null; Write-Host "Deleted security group $sg" }
    if (Test-KeyPair) { Invoke-Aws ec2 delete-key-pair --key-name $KeyName | Out-Null; Write-Host "Deleted key pair $KeyName" }
    Remove-SshConfig
    & ssh-keygen -R $Name 2>$null | Out-Null
    Write-Host "Done. Nothing of the dev VM is left in AWS."
}

switch ($Command) {
    "plan"    { Invoke-Plan }
    "up"      { Invoke-Up }
    "start"   { Invoke-Start }
    "stop"    { Invoke-Stop }
    "status"  { Invoke-Status }
    "destroy" { Invoke-Destroy }
}
