interface LabelIdLookupParams {
    /** The classes of the dataset, loaded if needed. */
    getLabels: () => Promise<{ annotation_label_name: string; annotation_label_id?: string }[]>;
    /** Creates the class and returns its ID. */
    createLabel: (className: string) => Promise<string>;
    /** The dataset of the classes. A creation is reused inside one dataset only. */
    getDatasetId: () => string;
}

type Label = Awaited<ReturnType<LabelIdLookupParams['getLabels']>>[number];

interface Creation {
    labelId: Promise<string>;
    /** The ID once the creation succeeds. */
    createdId?: string;
}

/**
 * Returns the function that finds the ID of a class by name and creates the class when it is
 * missing. Boxes drawn while a class is created share that creation, so a sticky new class is
 * created once. A failed creation is forgotten, so the next box tries again. A creation
 * whose class got another name is forgotten too, so the next box creates the class again.
 */
export const createLabelIdLookup = ({
    getLabels,
    createLabel,
    getDatasetId
}: LabelIdLookupParams) => {
    const creations = new Map<string, Creation>();

    const startCreation = (creationKey: string, className: string): Promise<string> => {
        const creation: Creation = { labelId: createLabel(className) };
        creations.set(creationKey, creation);
        creation.labelId.then(
            (labelId) => (creation.createdId = labelId),
            () => creations.delete(creationKey)
        );
        return creation.labelId;
    };

    return async (className: string): Promise<string> => {
        const labels = await getLabels();
        const existing = labels.find(
            (label) => label.annotation_label_name === className
        )?.annotation_label_id;
        if (existing) return existing;
        // The component stays mounted across a dataset switch, so a creation of the dataset
        // that is left must not answer for the one that is opened.
        const creationKey = `${getDatasetId()}\n${className}`;
        // No await between the lookup and the creation, so a second box always finds it.
        const creation = creations.get(creationKey);
        if (creation && !isRenamed(creation, labels)) return creation.labelId;
        return startCreation(creationKey, className);
    };
};

/** Call it when the list lacks the class name: a created ID in the list has another name now. */
const isRenamed = (creation: Creation, labels: Label[]): boolean =>
    creation.createdId !== undefined &&
    labels.some((label) => label.annotation_label_id === creation.createdId);
