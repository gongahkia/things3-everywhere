/* offline Apple-event inspection. execution sends are rejected, never forwarded.
 * compilation reads the installed dictionary; no application data is required.
 */
#include <Carbon/Carbon.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int full_descriptor = 0;

static void print_code(OSType value) {
    printf("%c%c%c%c", (char)(value >> 24), (char)(value >> 16),
           (char)(value >> 8), (char)value);
}

static void print_desc(const AEDesc *value) {
    print_code(value->descriptorType);
    if (value->descriptorType == typeObjectSpecifier ||
        value->descriptorType == typeInsertionLoc || value->descriptorType == typeAERecord) {
        long count = 0;
        AECountItems(value, &count);
        printf("{");
        for (long i = 1; i <= count; i++) {
            AEKeyword key;
            AEDesc item = {typeNull, NULL};
            if (AEGetNthDesc(value, i, typeWildCard, &key, &item) == noErr) {
                if (i > 1) printf(",");
                print_code(key);
                printf(":");
                print_desc(&item);
                AEDisposeDesc(&item);
            }
        }
        printf("}");
    } else if (value->descriptorType == typeUnicodeText || value->descriptorType == typeUTF8Text) {
        AEDesc utf8 = {typeNull, NULL};
        if (AECoerceDesc(value, typeUTF8Text, &utf8) == noErr) {
            Size size = AEGetDescDataSize(&utf8);
            char *text = calloc((size_t)size + 1, 1);
            if (text && AEGetDescData(&utf8, text, size) == noErr) printf("[%s]", text);
            free(text);
            AEDisposeDesc(&utf8);
        }
    } else if (AEGetDescDataSize(value) == 4) {
        OSType content = 0;
        AEGetDescData(value, &content, 4);
        printf("(");
        print_code(content);
        printf(")");
    }
}

static void print_target(const AppleEvent *event) {
    AEDesc address = {typeNull, NULL};
    if (AEGetAttributeDesc(event, keyAddressAttr, typeWildCard, &address) != noErr) return;
    ProcessSerialNumber target = {0, 0};
    OSStatus status = paramErr;
    if (address.descriptorType == typeProcessSerialNumber) {
        status = AEGetDescData(&address, &target, sizeof(target));
    } else if (address.descriptorType == typeKernelProcessID) {
        pid_t pid = 0;
        if (AEGetDescData(&address, &pid, sizeof(pid)) == noErr) status = GetProcessForPID(pid, &target);
    }
    FSRef location;
    if (status == noErr && GetProcessBundleLocation(&target, &location) == noErr) {
        CFURLRef url = CFURLCreateFromFSRef(NULL, &location);
        CFBundleRef bundle = url ? CFBundleCreate(NULL, url) : NULL;
        CFStringRef identifier = bundle ? CFBundleGetIdentifier(bundle) : NULL;
        char text[256];
        if (identifier && CFStringGetCString(identifier, text, sizeof(text), kCFStringEncodingUTF8))
            printf("target_bundle_id=%s\n", text);
        if (bundle) CFRelease(bundle);
        if (url) CFRelease(url);
    }
    AEDisposeDesc(&address);
}

static OSErr capture(const AppleEvent *event, AppleEvent *reply, AESendMode mode,
                     AESendPriority priority, SInt32 timeout, AEIdleUPP idle,
                     AEFilterUPP filter, SRefCon context) {
    OSType event_class = 0, event_id = 0;
    AEGetAttributePtr(event, keyEventClassAttr, typeType, NULL, &event_class, 4, NULL);
    AEGetAttributePtr(event, keyEventIDAttr, typeType, NULL, &event_id, 4, NULL);
    print_code(event_class);
    printf("/");
    print_code(event_id);
    const AEKeyword keys[] = {keyDirectObject, keyAEInsertHere, keyAEObjectClass, keyAEPropData};
    for (size_t i = 0; i < sizeof(keys) / sizeof(keys[0]); i++) {
        AEDesc param = {typeNull, NULL};
        if (AEGetParamDesc(event, keys[i], typeWildCard, &param) == noErr) {
            printf(" ");
            print_code(keys[i]);
            printf("=");
            print_desc(&param);
            AEDisposeDesc(&param);
        }
    }
    printf("\n");
    if (full_descriptor) {
        printf("send_mode=%ld send_priority=%d timeout_ticks=%ld\n", (long)mode, (int)priority, (long)timeout);
        print_target(event);
        Handle formatted = NULL;
        if (AEPrintDescToHandle(event, &formatted) != noErr || !formatted) return errAEEventNotHandled;
        printf("event_descriptor=");
        fwrite(*formatted, 1, strnlen(*formatted, (size_t)GetHandleSize(formatted)), stdout);
        printf("\n");
        DisposeHandle(formatted);
        const AEKeyword attributes[] = {keyAddressAttr, keyEventClassAttr, keyEventIDAttr, keySubjectAttr,
                                       enumConsiderations, enumConsidsAndIgnores, keyTimeoutAttr, keyInteractLevelAttr};
        for (size_t i = 0; i < sizeof(attributes) / sizeof(attributes[0]); i++) {
            AEDesc attribute = {typeNull, NULL};
            printf("attribute ");
            print_code(attributes[i]);
            printf("=");
            if (AEGetAttributeDesc(event, attributes[i], typeWildCard, &attribute) == noErr) {
                Handle text = NULL;
                if (AEPrintDescToHandle(&attribute, &text) == noErr && text) {
                    fwrite(*text, 1, strnlen(*text, (size_t)GetHandleSize(text)), stdout);
                    DisposeHandle(text);
                }
                AEDisposeDesc(&attribute);
            } else {
                printf("absent");
            }
            printf("\n");
        }
    }
    return errAEEventNotHandled;
}

int main(int argc, char **argv) {
    if (argc != 2 && argc != 3) return 2;
    if (argc == 3) {
        if (strcmp(argv[2], "--full") != 0) return 2;
        full_descriptor = 1;
    }
    FILE *file = fopen(argv[1], "rb");
    if (!file) return 2;
    if (fseek(file, 0, SEEK_END) != 0) { fclose(file); return 2; }
    long size = ftell(file);
    if (size <= 0 || size > 65536) { fclose(file); return 2; }
    rewind(file);
    char *source = malloc((size_t)size);
    if (!source) { fclose(file); return 2; }
    size_t read_size = fread(source, 1, (size_t)size, file);
    fclose(file);
    if (read_size != (size_t)size) { free(source); return 2; }
    ComponentInstance component = OpenDefaultComponent(kOSAComponentType, typeAppleScript);
    if (!component) { free(source); return 2; }
    AEDesc input = {typeNull, NULL};
    OSAID script = kOSANullScript, result = kOSANullScript;
    OSAError error = AECreateDesc(typeUTF8Text, source, size, &input);
    free(source);
    if (error == noErr) error = OSACompile(component, &input, kOSAModeNull, &script);
    AEDisposeDesc(&input);
    if (error != noErr) { CloseComponent(component); return 2; }
    /* abort before execution unless interception was successfully installed. */
    if (OSASetSendProc(component, NewOSASendUPP(capture), 0) != noErr) {
        OSADispose(component, script);
        CloseComponent(component);
        return 2;
    }
    error = OSAExecute(component, script, kOSANullScript, kOSAModeNeverInteract, &result);
    printf("execution_status=%d\n", (int)error);
    if (result != kOSANullScript) OSADispose(component, result);
    OSADispose(component, script);
    CloseComponent(component);
    return 0;
}
